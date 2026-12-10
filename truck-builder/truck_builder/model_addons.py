"""Model add-ons (owner 11-22, the Cybertruck front bumper; then its rear bumper, winches, cans, cases...): a GLB already
placed in the truck's export space (x forward, y left, z up from the ground) becomes one purchasable add-on on its own
socket. Every material in the GLB keeps its own glTF maps (turned into the engine's three, as rack_gear does), so a
Tripo model plus small hardware swatches comes over as it is.

Recipe "model_addons": {"<key>": {"glb": path, "name": UI name, "desc": UI desc, "price": 1500, "mass": 70,
    "category": "bumper", "camera": "hoods", "requires": ["<other addon type>", ...], "tex": 2048,
    "lights": [[x, up, left], ...]   lamps that come on with the headlights (ray + 2 flares each, as the CJ-7 bumper),
    "leds": [[x, up, left], ...]     small side LEDs that glow with the headlights (one flare each, facing away from the truck; no beam),
    "bar_leds": [[x, up, left, nx, nup, nleft(, size)], ...] one LED glow per diode; "spots": [{pos, dir, color, reach, inner, outer}] real lights;
    "alpha": {material: opacity 0..1} draws those materials see-through like the stock glass (lamp lenses, 11-26);
    "main_light": attributes of <MainHeadLight>, e.g. '_template="Multiply2" AttenEnd="120"': the headlight beam boost
    "winch": [x, up, left]}}         the cable exit: the add-on's WinchSocket (engine space, truck origin)

The mesh frame is "<key>_01" and the physics bone "Bone<Key>_cdt" (export_addon in chassis_blender); the add-on type is
"<truck>_<key>", the socket "<Truck><Key>", rooted on ChassisBone_cdt with no default (the truck starts without it).
"""
from __future__ import annotations

import json
import struct
from pathlib import Path


def camel(s: str) -> str:
    return "".join(p[:1].upper() + p[1:] for p in s.split("_"))


def frame(key: str) -> str:
    return f"{key}_01"


def bone(key: str) -> str:
    return f"Bone{camel(key)}_cdt"


def mesh_name(r, key: str) -> str:
    return f"{r.name}_{key}"


def glb_materials(glb: Path) -> list[str]:
    data = Path(glb).read_bytes()
    n = struct.unpack_from("<I", data, 12)[0]
    J = json.loads(data[20:20 + n])
    return [m.get("name", f"mat{i}") for i, m in enumerate(J.get("materials", []))]


def blender_spec(r, media: Path) -> dict:
    out = {}
    for key, A in r.model_addons.items():
        out[key] = {"glb": str(A["glb"]), "frame": frame(key), "bone": bone(key), "shared": A.get("shared_materials", []), "collision": A.get("collision", "hull"),
                    "out": str(media / "meshes" / "trucks" / "tuning" / f"{mesh_name(r, key)}.fbx")}
    return out


ACCENT_WHITE = 220                                   # the paint albedo's white: a preset tint c * 255 / 220 lands on colour c


#: custom paint slots (owner 11-29 17:15: "3 colors to adjust but only the main body works ... tie the other 2 in to the
#: other 2 colors on the cage"). THREE_COLORS tint mask: red = slot 1 (body), green = slot 2, blue = slot 3. In skin_00
#: the orange accents take slot 2, the frame-black tube parts take slot 3; both on a whitened albedo so the tint shows.
# 18:11 owner screenshot: green/blue masks are NOT slots 2/3 here (parts drew the whitened albedo untinted, "white and
# crusty"); only the red mask is proven. Slots 2/3 OFF until the stock cc maps are decoded.
FRAME_BLACK = ()
PAINT_SLOTS = False


def accent_mask(rgb):
    """orange accent pixels (hue 8..45 deg, saturated): what the truck's paint preset recolours (OREV 11-28 schemes)"""
    import numpy as np
    a = rgb.astype(np.float32) / 255; mx, mn = a.max(-1), a.min(-1); d = np.maximum(mx - mn, 1e-6)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    return ((mx - mn) / np.maximum(mx, 1e-6) > .45) & (mx > .35) & (h > 8) & (h < 45)


def accent_hex(rgb) -> str:
    return "".join(f"{int(v):02x}" for v in rgb)


def accent_overrides(r, n: str) -> str:
    """one MaterialOverride per paint SCHEME skin: the accent's albedo with the scheme colour baked in, and a black (no
    tint) mask. 11-29: a BLUE tint mask drew white on add-ons in game; only albedo swaps + the RED mask are proven."""
    from .art import scheme_skins
    # 11-29: the plain presets set their accent EXPLICITLY too (the part's own orange albedo): with no override of the
    # preset's name, the garage kept the last scheme's colour (owner: Olive Drab showed blue accents)
    plain = "".join(f'\t\t<MaterialOverride AlbedoMap="trucks/{n}__d.tga" MaterialColorType="THREE_COLORS" Name="{r.name}_{st["skin"]}" '
                    f'ShadingMap="trucks/{n}__sh_d.tga" TargetMaterialName="{n}" TintMap="trucks/{r.name}_notint_cc__d.tga" />\n'
                    for st in r.paint_sets["sets"])
    from .art import CUSTOM_SKIN                   # custom paint (skin_00): the accent keeps its own orange, no tint
    plain += (f'\t\t<MaterialOverride AlbedoMap="trucks/{n}__d.tga" MaterialColorType="THREE_COLORS" Name="{CUSTOM_SKIN}" '
              f'ShadingMap="trucks/{n}__sh_d.tga" TargetMaterialName="{n}" TintMap="trucks/{r.name}_notint_cc__d.tga" />\n')
    return plain + "".join(f'\t\t<MaterialOverride AlbedoMap="trucks/{n}_{accent_hex(a)}__d.tga" MaterialColorType="THREE_COLORS" Name="{r.name}_{sk}" '
                   f'ShadingMap="trucks/{n}__sh_d.tga" TargetMaterialName="{n}" TintMap="trucks/{r.name}_notint_cc__d.tga" />\n'
                   for sk, _b, a in scheme_skins(r))


def material_rows(glb: Path, alpha: dict | None = None, accents=(), r=None) -> str:
    """alpha {material: opacity}: drawn see-through like the stock glass (__d_a albedo, Blending="alpha"), e.g. lamp lenses.
    accents: materials whose orange pixels take the paint preset's accent colour (needs r with paint_sets)"""
    alpha = alpha or {}

    def row(n):
        a = n in alpha
        return (f'\t<Material Name="{n}" AlbedoMap="trucks/{n}__d{"_a" if a else ""}.tga" NormalMap="trucks/{n}__n_d.tga" '
                f'ShadingMap="trucks/{n}__sh_d.tga"' + (' Blending="alpha"' if a else '') + ' />\n')
    rows = "".join(row(n) for n in glb_materials(glb))
    acc = [n for n in glb_materials(glb) if n in accents]
    over = "".join(accent_overrides(r, n) for n in acc) if (acc and r is not None and r.paint_sets) else ""
    # 11-29: an add-on that uses the truck's own body material (bed cap, bed cover, factory fascia) takes the body paint:
    # the same per-skin overrides as the body (built meshes had none, so these parts never followed the preset)
    if r is not None and r.paint_sets:
        from .art import CUSTOM_SKIN
        over += "".join(f'\t\t<MaterialOverride AlbedoMap="trucks/{n}_paint__d.tga" MaterialColorType="THREE_COLORS" '
                        f'Name="{CUSTOM_SKIN}" ShadingMap="trucks/{n}__sh_d.tga" TargetMaterialName="{n}" '
                        f'TintMap="trucks/{r.name}_slot3_cc__d.tga" />\n' for n in glb_materials(glb) if n in FRAME_BLACK)
    if r is not None and r.paint_sets and f"{r.name}_body" in glb_materials(glb):
        from .art import scheme_skins
        n = f"{r.name}_body"
        sk = [(st["skin"], st["skin"]) for st in r.paint_sets["sets"]] + [(k, base) for k, base, _a in scheme_skins(r)]
        over += "".join(f'\t\t<MaterialOverride AlbedoMap="trucks/{r.name}_{base}_wt__d.tga" MaterialColorType="THREE_COLORS" '
                        f'Name="{r.name}_{k}" ShadingMap="trucks/{r.name}_{base}_sh_d.tga" TargetMaterialName="{n}" '
                        f'TintMap="trucks/{r.name}_{base}_cc__d.tga" />\n' for k, base in sk)
        from .art import CUSTOM_SKIN, custom_base  # custom paint follows onto the cap, bed cover and fascia
        cb = custom_base(r)
        if cb:
            over += (f'\t\t<MaterialOverride AlbedoMap="trucks/{r.name}_{cb}_wt__d.tga" MaterialColorType="THREE_COLORS" '
                     f'Name="{CUSTOM_SKIN}" ShadingMap="trucks/{r.name}_{cb}_sh_d.tga" TargetMaterialName="{n}" '
                     f'TintMap="trucks/{r.name}_{cb}_cc__d.tga" />\n')
    if over:
        rows = "\t<MaterialOverrides>\n" + over + "\t</MaterialOverrides>\n" + rows
    return rows


def write_textures(r, d: Path) -> list[str]:
    from . import rack_gear
    names = []
    for key, A in r.model_addons.items():
        for n in glb_materials(Path(A["glb"])):
            if n in A.get("shared_materials", []):      # the truck already ships these maps (e.g. its body's)
                continue
            got = rack_gear.write_maps(Path(A["glb"]), n, d, A.get("tex", 2048), material=n)
            if n in A.get("alpha", {}):                     # see-through: the albedo with a constant opacity, as __d_a
                from PIL import Image
                import vehicle_pak as vp
                im = Image.open(d / f"{n}__d.tga").convert("RGBA")
                im.putalpha(round(255 * A["alpha"][n]))
                vp.write_tga(str(d / f"{n}__d_a.tga"), im, alpha_from_image=True)
                (d / f"{n}__d.tga").unlink()
                got = [f"{n}__d_a" if g == f"{n}__d" else g for g in got]
            names += got
            if n in FRAME_BLACK and r.paint_sets:          # custom paint slot 3: whitened black + a full BLUE mask
                import numpy as np
                from PIL import Image
                import vehicle_pak as vp
                rgb3 = np.asarray(Image.open(d / f"{n}__d.tga").convert("RGB")).astype(np.float32)
                lum3 = rgb3 @ np.array([.299, .587, .114], np.float32)
                g3 = np.clip(lum3 / max(float(np.median(lum3)), 1.0) * ACCENT_WHITE, 0, 255).astype(np.uint8)
                vp.write_tga(str(d / f"{n}_paint__d.tga"), Image.fromarray(np.stack([g3, g3, g3], -1))); names.append(f"{n}_paint__d")
                if f"{r.name}_slot3_cc__d" not in names:
                    vp.write_tga(str(d / f"{r.name}_slot3_cc__d.tga"), Image.new("RGB", (8, 8), (0, 0, 255))); names.append(f"{r.name}_slot3_cc__d")
            if n in A.get("accents", ()):                   # paint-matched accent: one albedo per scheme accent colour
                import numpy as np
                from PIL import Image
                import vehicle_pak as vp
                from .art import scheme_skins
                rgb = np.asarray(Image.open(d / f"{n}__d.tga").convert("RGB")).copy()
                m = accent_mask(rgb)
                if not m.any():
                    raise SystemExit(f"accent {n}: no orange pixels to recolour")
                lum = rgb.astype(np.float32) @ np.array([.299, .587, .114], np.float32)
                k = lum[m] / max(float(np.median(lum[m])), 1.0)          # the part's own shading, around 1
                for a in sorted({a for _s, _b, a in scheme_skins(r)}):
                    out = rgb.copy(); out[m] = np.clip(np.array(a, np.float32)[None, :] * k[:, None], 0, 255).astype(np.uint8)
                    vp.write_tga(str(d / f"{n}_{accent_hex(a)}__d.tga"), Image.fromarray(out)); names.append(f"{n}_{accent_hex(a)}__d")
                # custom paint slot 2: the orange whitened (shading kept) + a GREEN mask over exactly those pixels
                if PAINT_SLOTS:
                    wt = rgb.copy(); wt[m] = np.clip(ACCENT_WHITE * k, 0, 255).astype(np.uint8)[:, None].repeat(3, 1)
                    vp.write_tga(str(d / f"{n}_paint__d.tga"), Image.fromarray(wt)); names.append(f"{n}_paint__d")
                    mk = np.zeros_like(rgb); mk[m] = (0, 255, 0)
                    vp.write_tga(str(d / f"{n}_paint_cc__d.tga"), Image.fromarray(mk)); names.append(f"{n}_paint_cc__d")
                if f"{r.name}_notint_cc__d" not in names:
                    vp.write_tga(str(d / f"{r.name}_notint_cc__d.tga"), Image.new("RGB", (8, 8), (0, 0, 0))); names.append(f"{r.name}_notint_cc__d")
    return names


def convert_all(r, media: Path) -> None:
    from saber import convert
    from . import gates
    r.model_meshes = {}
    for key, A in r.model_addons.items():
        base = mesh_name(r, key)
        fx = media / "meshes" / "trucks" / "tuning" / f"{base}.fbx"
        fx.with_suffix(".xml").write_text(f"<CombineXMesh>\n{material_rows(Path(A['glb']), A.get('alpha'), A.get('accents', ()), r)}</CombineXMesh>\n", encoding="utf-8")
        res = convert.convert(base, "trucks/tuning", game="expeditions")
        if not res["ok"]:
            print("\n".join(convert.interesting(res["log"])) or res["log"][-3000:])
            raise SystemExit(f"converter refused the model add-on {base} (code {res['code']})")
        blob = Path(res["output"]).read_bytes()
        for n in glb_materials(Path(A["glb"])):
            if not gates.mesh_has_material(blob, n):
                raise SystemExit(f"the model add-on {base} converted without material {n}: the game would not draw it")
        r.model_meshes[key] = Path(res["output"])
        print(f"converted: {base} {res['size']:,} B")


def _v(p) -> str:
    return "(" + "; ".join(f"{c:.3f}" for c in p) + ")"


def lights_xml(lamps, leds=(), bar_leds=(), spots=(), reverse_leds=(), reverse_lights=()) -> str:
    rows = [f'			<Model _template="HeadLightRay" Org="{_v(p)}" />' for p in lamps]
    for p in lamps:
        rows.append(f'			<Flare _template="HeadLight" Color="g(255; 240; 220) x 0.5" Size="0.3" Pos="{_v(p)}" />')
        rows.append(f'			<Flare _template="HeadLight" Color="g(255; 240; 220) x 0.5" Size="0.08" Pos="{_v(p)}" />')
    for p in leds:
        rows.append(f'\t\t\t<Flare _template="IgnitionSignalWhite" Color="g(255; 244; 225) x 0.9" Size="0.07" Pos="{_v(p)}" '
                    f'Dir="(0; 0; {1 if p[2] > 0 else -1})" DirAngle="170" ColorMultAtDay="0.6" />')
    for q in bar_leds:                          # as the game's own bars: one small LED glow per diode
        rows.append(f'\t\t\t<Flare _template="LED" Size="{q[6] if len(q) > 6 else 0.05}" Pos="{_v(q[:3])}" Dir="{_v(q[3:6])}" />')
    head = ""
    if spots:                                   # real light on the ground, in the group that follows the headlights
        head = "\t\t<HeadLight>\n" + "".join(
            f'\t\t\t<Light AttenEnd="{q["reach"]}" Color="{q["color"]}" InnerCone="{q["inner"]}" OuterCone="{q["outer"]}" '
            f'Dir="{_v(q["dir"])}" Pos="{_v(q["pos"])}" />\n' for q in spots) + "\t\t</HeadLight>\n"
    rev = ""
    if reverse_leds or reverse_lights:          # owner 11-28: lamps that come on only in reverse (as the ANK XM75 rear bumper)
        rev = "\t\t<ReverseSignals>\n" + "".join(
            (f'\t\t\t<Light _template="ReverseSignal" Pos="{_v(p)}" />\n' if not isinstance(p, dict) else
             # aimed flood (owner 11-28: point at the ground behind and light it); the template is dim grey, reach 12, 160 deg
             f'\t\t\t<Light _template="ReverseSignal" AttenEnd="{p["reach"]}"'
             + (f' AttenStart="{p["start"]}"' if "start" in p else "") + f' Color="{p["color"]}" InnerCone="{p["inner"]}" '
             f'OuterCone="{p["outer"]}" Dir="{_v(p["dir"])}" Pos="{_v(p["pos"])}" />\n') for p in reverse_lights) + "".join(
            f'\t\t\t<Flare _template="ReverseSignal" Color="g(255; 255; 255) x 0.8" Size="{q[6] if len(q) > 6 else 0.05}" '
            f'Pos="{_v(q[:3])}" Dir="{_v(q[3:6])}" />\n' for q in reverse_leds) + "\t\t</ReverseSignals>\n"
    return ("\t<ModelAttachments>\n" + head + "\t\t<MainHeadLight>\n" + "\n".join(rows) + "\n\t\t</MainHeadLight>\n" + rev
            + "\t</ModelAttachments>\n")


def addons(r) -> tuple[str, dict[str, bytes]]:
    # add-ons naming the same "socket" share one slot; one of them may be its "default" (the factory part, owner
    # 11-22: the stock lower front is the default, the Expedition Front Bumper replaces it)
    block, files, slots = "", {}, {}
    for key, A in r.model_addons.items():
        if A.get("mesh_only"):                       # its classes are written elsewhere (outfit.py)
            continue
        slots.setdefault(A.get("socket", key), []).append(key)
    for slot, keys in slots.items():
        sock = f"{camel(r.name)}{camel(slot)}"
        dflt = [k for k in keys if r.model_addons[k].get("default")]
        if len(dflt) > 1:
            raise SystemExit(f"model_addons: slot {slot} has more than one default: {dflt}")
        da = f' DefaultAddon="{mesh_name(r, dflt[0])}"' if dflt else ""
        block += (f'\t\t<AddonSockets{da}>\n\t\t\t<Socket Names="{sock}" Offset="(0; 0; 0)" '
                  f'ParentFrame="ChassisBone_cdt" />\n\t\t</AddonSockets>\n')
    for key, A in r.model_addons.items():
        if A.get("mesh_only"):
            files[f"prebuild/meshes/trucks_tuning_{mesh_name(r, key)}"] = Path(r.model_meshes[key]).read_bytes()
            continue
        sock = f"{camel(r.name)}{camel(A.get('socket', key))}"
        req = "".join(f'\t\t<RequiredAddon Types="{t}" />\n' for t in A.get("requires", []))
        m = mesh_name(r, key)
        tpl = '<_templates Include="trucks" />\n' if A.get("lights") or A.get("leds") else ""
        lights = lights_xml(A.get("lights", []), A.get("leds", []), A.get("bar_leds", []), A.get("spots", []),
                            A.get("reverse_leds", []), A.get("reverse_lights", [])) if A.get("lights") or A.get("leds") else ""
        if A.get("main_light"):                    # boosts the truck's own headlight beam, as every stock spotlight add-on does
            lights += f'\t<MainHeadLight {A["main_light"]} />\n'
        winch = f'\t\t<WinchSocket Pos="{_v(A["winch"])}" />\n' if A.get("winch") else ""
        files[f"classes/trucks/{r.name}_tuning/{m}.xml"] = f"""{tpl}<TruckAddon>
	<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tuning/{m}" MeshFrame="{frame(key)}">
		<Body{' Collisions="None"' if A.get("collision") == "none" else ""} ImpactType="Truck" Mass="{A.get("mass", 40)}" ModelFrame="{bone(key)}">
			<Constraint Type="Rigid" />
		</Body>
	</PhysicsModel>
{lights}	<GameData
		CameraPreset="{A.get("camera", "hoods")}"
		Category="{A.get("category", "bumper")}"
		IsCustomizable="true"
		Price="{A.get("price", 0)}"
		UnlockByExploration="false"
		UnlockByRank="1"
	>
		<UiDesc UiDesc="{A["desc"]}" UiIcon30x30="" UiIcon40x40="" UiName="{A["name"]}" />
{winch}{req}		<InstallSocket Type="{sock}" />
	</GameData>
</TruckAddon>
""".encode("utf-8")
        files[f"prebuild/meshes/trucks_tuning_{m}"] = Path(r.model_meshes[key]).read_bytes()
    return block, files
