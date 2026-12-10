"""Gear for the truck's own roof rack (owner 11-13, the Espolon): four slots on the bed, two by two,
each taking one fuel pack, parts case or battery. Each is a Tripo model made from a real product
photo, kept low (the rack's bed is low and its galleries 6 cm).

Laid out as the stock Yar 87 roofrack's gear (yar_87_roofrack_01_slot_01_fuel etc.): one socket per
slot, three consumable addons on it, each needing the rack and hidden once used up. Each slot and
item is its own mesh in truck space with its own bone, as the rack is; the models keep their own
textures (glTF maps turned into the engine's: albedo, normal with green flipped, shading R metal
G rough B AO).

Recipe "rack": {..., "gear": {"items": {"fuel": {"glb": path, "fit": 0.40, "price": 200,
"capacity": 15}, "parts": {...}, "battery": {...}}, "inset": 0.04}}
"""
from __future__ import annotations

import io
import json
import struct
from pathlib import Path

KINDS = {   # item -> (TruckData attribute, hide block, stock UI key)
    "fuel": ("FuelCapacity", "FuelHide", "FUEL"),
    "parts": ("RepairsCapacity", "RepairsHide", "REPAIR"),
    "battery": ("ElectricChargeCapacity", "BatteryHide", "BATTERY"),
}
# owner 11-13: only the fuel cans could be fitted. Stock (yar_87_roofrack_01_slot_01_*) gives
# IsCustomizable to the fuel can alone and ends every slot item's name in _fuel/_repair/_battery;
# the parts and battery now do the same. The fuel keeps its old name: saves already carry it.
CUSTOMIZABLE = {"fuel"}
TAIL = {"parts": "repair", "battery": "battery"}
TEX = 1024


def camel(name: str) -> str:
    return "".join(p[:1].upper() + p[1:] for p in name.split("_"))


def slots(K) -> list[tuple[float, float]]:
    """the four slot centres on the bed (export space x, y), back pair first"""
    G = K["gear"]
    FX, BX, HW = K["front"], K["back"], K["half_width"]
    inset = G.get("inset", 0.04)
    x0, x1 = BX + inset, FX - inset
    xs = (x0 + (x1 - x0) * 0.25, x0 + (x1 - x0) * 0.75)
    ys = (HW / 2, -HW / 2)
    return [(x, y) for x in xs for y in ys]


def mesh_name(r, i: int, k: str) -> str:
    if k in TAIL:
        return f"{r.name}_rack_slot_{i + 1}_{TAIL[k]}"
    return f"{r.name}_rack_{k}_{i + 1}"


def frame(i: int, k: str) -> str:
    return f"gear_{k}_{i + 1}"


def bone(i: int) -> str:
    return f"BoneRackSlot{i + 1}_cdt"


def material(r, k: str) -> str:
    return f"{r.name}_gear_{k}"


def material_rows(r, k: str) -> str:
    n = material(r, k)
    return (f'\t<Material Name="{n}" AlbedoMap="trucks/{n}__d.tga" NormalMap="trucks/{n}__n_d.tga" '
            f'ShadingMap="trucks/{n}__sh_d.tga" />\n')


def _glb_images(glb: Path, material: str | None = None) -> dict:
    """base colour, normal, metallic-roughness and occlusion images of the GLB's first material,
    or of the one named `material`"""
    from PIL import Image
    data = glb.read_bytes()
    n = struct.unpack_from("<I", data, 12)[0]
    J = json.loads(data[20:20 + n])
    binoff = 20 + n + 8
    m = next((x for x in J["materials"] if x.get("name") == material), None) if material else J["materials"][0]
    if m is None:
        raise SystemExit(f"no material {material} in {glb}")
    pbr = m.get("pbrMetallicRoughness", {})
    refs = {"base": pbr.get("baseColorTexture"), "mr": pbr.get("metallicRoughnessTexture"),
            "normal": m.get("normalTexture"), "ao": m.get("occlusionTexture")}
    out = {}
    for key, ref in refs.items():
        if not ref:
            continue
        img = J["images"][J["textures"][ref["index"]]["source"]]
        bv = J["bufferViews"][img["bufferView"]]
        raw = data[binoff + bv.get("byteOffset", 0): binoff + bv.get("byteOffset", 0) + bv["byteLength"]]
        out[key] = Image.open(io.BytesIO(raw)).convert("RGB")
    return out


def write_textures(r, d: Path) -> list[str]:
    names = []
    for k, it in r.rack["gear"]["items"].items():
        names += write_maps(Path(it["glb"]), material(r, k), d)
    return names


def write_maps(glb: Path, n: str, d: Path, tex: int = TEX, material: str | None = None) -> list[str]:
    """a Tripo GLB's maps as the engine's three for material n (also the full rack's tent, fullrack.py)"""
    from PIL import Image
    import vehicle_pak as vp
    names = []
    im = _glb_images(glb, material)
    if "base" not in im:
        raise SystemExit(f"{n}: no base colour in {glb}")
    size = (tex, tex)
    vp.write_tga(str(d / f"{n}__d.tga"), im["base"].resize(size, Image.LANCZOS))
    if "normal" in im:
        red, green, blue = im["normal"].resize(size, Image.LANCZOS).split()
        # glTF normals are green up; the game reads green down (FOB normal-map fix, 10-28)
        nrm = Image.merge("RGB", (red, green.point(lambda v: 255 - v), blue))
    else:
        nrm = Image.new("RGB", (64, 64), (128, 128, 255))
    vp.write_tga(str(d / f"{n}__n_d.tga"), nrm)
    if "mr" in im:           # glTF: G roughness, B metal -> engine: R metal, G roughness, B AO (none: 255)
        _, g, b = im["mr"].resize(size, Image.LANCZOS).split()
        sh = Image.merge("RGB", (b, g, Image.new("L", size, 255)))
    else:
        sh = Image.new("RGB", (64, 64), (0, 200, 255))
    vp.write_tga(str(d / f"{n}__sh_d.tga"), sh)
    names += [f"{n}__d", f"{n}__n_d", f"{n}__sh_d"]
    return names


def blender_spec(r, media: Path) -> dict:
    """what the Blender stage needs: the items and where each slot's mesh goes"""
    G = r.rack["gear"]
    outs = {f"{i}_{k}": str(media / "meshes" / "trucks" / "tuning" / f"{mesh_name(r, i, k)}.fbx")
            for i in range(4) for k in G["items"]}
    return {"items": {k: {"glb": v["glb"], "fit": v["fit"], "faces": v.get("faces", 9000),
                          "material": material(r, k)} for k, v in G["items"].items()},
            "slots": slots(r.rack), "out": outs}


def addons(r, meshes: dict) -> tuple[str, dict[str, bytes]]:
    """(sockets, files): a socket per slot, and on each a consumable addon per item"""
    G = r.rack["gear"]
    sock = lambda i: f"{camel(r.name)}RackSlot{i + 1}"
    block = "".join(f'\t\t<AddonSockets>\n\t\t\t<Socket Names="{sock(i)}" Offset="(0; 0; 0)" '
                    f'ParentFrame="ChassisBone_cdt" />\n\t\t</AddonSockets>\n' for i in range(4))
    files = {}
    for i in range(4):
        for k, it in G["items"].items():
            attr, hide, ui = KINDS[k]
            m = mesh_name(r, i, k)
            custom = '\n\t\tIsCustomizable="true"' if k in CUSTOMIZABLE else ""
            files[f"classes/trucks/{r.name}_tuning/{m}.xml"] = f"""<TruckAddon>
	<TruckData {attr}="{it["capacity"]}" />
	<{hide}>
		<Mesh Frame="{frame(i, k)}" HideThreshold="0.0" />
	</{hide}>
	<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tuning/{m}" MeshFrame="{frame(i, k)}">
		<Body Collisions="None" ImpactType="Truck" Mass="{it.get("mass", 15)}" ModelFrame="{bone(i)}">
			<Constraint Type="Rigid" />
		</Body>
	</PhysicsModel>
	<GameData
		CameraPreset="supplies_roof"
		Category="top"
		IsConsumable="true"{custom}
		Price="{it.get("price", 200)}"
		UnlockByExploration="false"
		UnlockByRank="1"
	>
		<UiDesc UiDesc="UI_TUNING_ROOFRACK_{ui}_DESC" UiIcon30x30="" UiIcon40x40="" UiName="UI_TUNING_ROOFRACK_{ui}_NAME" />
		<RequiredAddon Types="{r.name}_roofrack" />
		<InstallSocket Type="{sock(i)}" />
	</GameData>
</TruckAddon>
""".encode("utf-8")
            files[f"prebuild/meshes/trucks_tuning_{m}"] = Path(meshes[(i, k)]).read_bytes()
    return block, files
