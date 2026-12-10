"""The truck's textures and its mesh material list."""

from __future__ import annotations

from pathlib import Path

from . import paths

paths.setup()
from saber import gamepaths  # noqa: E402

TWO_SIDED = ' TwoSided="true"'           # the body's inner walls are its shell's back faces


def cell_uv(i: int) -> tuple[float, float]:
    return ((i % 4 + 0.5) / 4, 1 - (i // 4 + 0.5) / 4)


def worn_steel(r, px: int, seed: int = 5):
    """Black-painted steel gone to rust, for a face laid across the cell (u across the
    truck, v its short side, so 1 px of v is ~10x shorter in metres than 1 px of u).
    Rust takes the bottom and both edges first, as water sits there; elsewhere paint
    flakes in patches with pitting in them."""
    import numpy as np
    from PIL import Image
    from scipy.ndimage import gaussian_filter
    rng = np.random.default_rng(seed)
    noise = lambda su, sv: (lambda a: (a - a.mean()) / (a.std() + 1e-9))(
        gaussian_filter(rng.standard_normal((px, px)), (sv, su)))
    v = np.linspace(1, 0, px)[:, None]                      # image rows: top = v 1
    u = np.linspace(0, 1, px)[None, :]
    edge = np.maximum(np.exp(-v / 0.18), 0.7 * np.exp(-(1 - v) / 0.10))   # bottom most, top lip less
    ends = np.exp(-np.minimum(u, 1 - u) / 0.05)
    # patches ~5-15 cm: 92 px/m along u, ~980 px/m along v (see the docstring)
    field = 1.1 * edge + 0.8 * ends + 0.45 * noise(5, 45) + 0.2 * noise(1.2, 12) - 0.75
    rust = np.clip(field / 0.3, 0, 1)
    paint = np.array(r.palette["steel"], float) * (1 + 0.12 * noise(8, 70)[..., None])
    dirt = np.clip(0.5 + 0.5 * noise(3, 30), 0, 1)[..., None] * (0.3 + 0.7 * (1 - v)[..., None])
    paint = paint * (1 - 0.25 * dirt) + np.array([70, 60, 50]) * 0.25 * dirt        # road grime
    tone = np.clip(0.5 + 0.35 * noise(2, 20) + 0.2 * noise(0.7, 6), 0, 1)[..., None]
    rcol = np.array([62, 32, 19]) * (1 - tone) + np.array([132, 68, 32]) * tone
    pits = (noise(0.6, 5) > 1.8)[..., None] & (rust[..., None] > 0.4)
    img = paint * (1 - rust[..., None]) + rcol * rust[..., None]
    img = np.where(pits, img * 0.55, img)
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")


def steel_palette(r):
    """1024 px, 4 x 4 cells of 256 px, in r.palette order (cell_uv reads them back); all
    flat but 'worn', which is a picture (worn_steel)"""
    from PIL import Image
    c = 256
    img = Image.new("RGB", (4 * c, 4 * c), r.palette["steel"])
    for i, (k, rgb) in enumerate(r.palette.items()):
        at = ((i % 4) * c, (i // 4) * c)
        img.paste(worn_steel(r, c) if k == "worn" else Image.new("RGB", (c, c), rgb), at)
    return img


def write_textures(r, root: Path) -> list[str]:
    from PIL import Image
    import vehicle_pak as vp
    d = root / "textures" / "trucks"
    d.mkdir(parents=True, exist_ok=True)
    names = []
    body = r.body_rust
    if not body.is_file():
        raise SystemExit(f"no body texture {body}")
    for part, img in (("body", Image.open(body).convert("RGB")), ("steel", steel_palette(r))):
        vp.write_tga(str(d / f"{r.name}_{part}__d.tga"), img)
        if part == "body" and r.paint:
            import alpine_paint as ap
            fbx = gamepaths.media_root("expeditions") / "meshes" / "trucks" / f"{r.name}.fbx"
            keep = ap.lens_mask(str(fbx), r.headlamps, img.size[0]) if fbx.is_file() else None
            wt, cc, r.factory = ap.paint_maps(img, keep)
            vp.write_tga(str(d / f"{r.name}_body_wt__d.tga"), wt)
            vp.write_tga(str(d / f"{r.name}_body_cc__d.tga"), cc)
            names += [f"{r.name}_body_wt__d", f"{r.name}_body_cc__d"]
        flat = Image.new("RGB", (64, 64), (128, 128, 255))
        normal = flat
        if part == "body" and r.body_normal:
            # baked with green up; the game reads green down (FOB normal-map fix, 10-28)
            red, green, blue = Image.open(r.body_normal).convert("RGB").split()
            normal = Image.merge("RGB", (red, green.point(lambda v: 255 - v), blue))
        vp.write_tga(str(d / f"{r.name}_{part}__n_d.tga"), normal)
        names += [f"{r.name}_{part}__d", f"{r.name}_{part}__n_d"]
    # window glass: a faint grey-green tint, mostly see-through (stock glass is alpha-blended,
    # e.g. tatra_805_glass_mat, __d_a)
    if r.interior:                         # the modelled cab's own maps, made with it (Interior/build_interior.py)
        for key, suffix in (("d", "__d"), ("n", "__n_d"), ("sh", "__sh_d")):
            vp.write_tga(str(d / f"{r.name}_interior{suffix}.tga"), Image.open(r.interior[key]).convert("RGB"))
            names.append(f"{r.name}_interior{suffix}")
        if r.interior.get("e"):                # glow (screen, ambient line), OREV 11-29: EmissiveMap, as the map models' coals
            vp.write_tga(str(d / f"{r.name}_interior__em_d.tga"), Image.open(r.interior["e"]).convert("RGB"))
            names.append(f"{r.name}_interior__em_d")
        for v, png in (r.interior.get("variants") or {}).items():     # other interior colours, same UVs (OREV 11-29)
            vp.write_tga(str(d / f"{r.name}_interior_{v}__d.tga"), Image.open(png).convert("RGB"))
            names.append(f"{r.name}_interior_{v}__d")
    pane = Image.new("RGBA", (64, 64), r.glass)
    if r.glass_outside:                                # right half: the outer faces (chassis_blender)
        pane.paste(tuple(r.glass_outside), (32, 0, 64, 64))
    if r.glass_tex:                                    # the truck's own glass texture (uvs kept, chassis_blender)
        pane = Image.open(r.glass_tex["d"]).convert("RGBA")
    vp.write_tga(str(d / f"{r.name}_glass__d_a.tga"), pane, alpha_from_image=True)
    vp.write_tga(str(d / f"{r.name}_glass__n_d.tga"),
                 Image.open(r.glass_tex["n"]).convert("RGB") if r.glass_tex else Image.new("RGB", (64, 64), (128, 128, 255)))
    # glossy, as Saber's sample truck glass (mod_scout_glass__sh_d: R 0, G 30, B 255, measured 11-07):
    # without a shading map the glass never shines and reads as nothing (owner 11-07)
    vp.write_tga(str(d / f"{r.name}_glass__sh_d.tga"), Image.new("RGB", (64, 64), (0, 30, 255)))
    names += [f"{r.name}_glass__d_a", f"{r.name}_glass__n_d", f"{r.name}_glass__sh_d"]
    if r.carrier and r.carrier.get("spare"):           # the game's tyre and rim, as our own textures (spare.py)
        from . import spare
        for m in spare.prepare(r, d)["materials"]:
            names += [m["AlbedoMap"], m["NormalMap"], m["ShadingMap"]]
    if r.chassis:                          # a bought chassis keeps its own maps (chassis_blender "chassis")
        from . import rack_gear
        im = rack_gear._glb_images(Path(r.chassis["glb"]), r.chassis["material"])
        size = (r.chassis.get("tex", 2048),) * 2
        n = f"{r.name}_chassis"
        vp.write_tga(str(d / f"{n}__d.tga"), im["base"].resize(size, Image.LANCZOS))
        red, green, blue = im["normal"].resize(size, Image.LANCZOS).split()
        vp.write_tga(str(d / f"{n}__n_d.tga"), Image.merge("RGB", (red, green.point(lambda v: 255 - v), blue)))
        _, g, b = im["mr"].resize(size, Image.LANCZOS).split()       # glTF G rough, B metal -> R metal, G rough, B AO
        ao = im["ao"].resize(size, Image.LANCZOS).split()[0] if "ao" in im else Image.new("L", size, 255)
        vp.write_tga(str(d / f"{n}__sh_d.tga"), Image.merge("RGB", (b, g, ao)))
        names += [f"{n}__d", f"{n}__n_d", f"{n}__sh_d"]
    if r.rack and r.rack.get("gear"):      # the rack gear's own maps (rack_gear.py)
        from . import rack_gear
        names += rack_gear.write_textures(r, d)
    if r.fullrack and r.fullrack.get("tent"):   # the full rack's roof-top tent keeps its own maps (fullrack.py)
        from . import rack_gear
        T = r.fullrack["tent"]
        n = f"{r.name}_gear_tent"
        names += rack_gear.write_maps(Path(T["glb"]), n, d, T.get("tex", 2048))
        # owner 11-16: the GLB's own albedo has Tripo's fake lettering; the Jeep tent's cleaned maps
        # (build_cj7_rtt.clean_words, same GLB, same UVs) replace it. Normal saved from the glTF: green up.
        size = (T.get("tex", 2048),) * 2
        if T.get("albedo"):
            vp.write_tga(str(d / f"{n}__d.tga"), Image.open(T["albedo"]).convert("RGB").resize(size, Image.LANCZOS))
        if T.get("normal"):
            red, green, blue = Image.open(T["normal"]).convert("RGB").resize(size, Image.LANCZOS).split()
            vp.write_tga(str(d / f"{n}__n_d.tga"), Image.merge("RGB", (red, green.point(lambda v: 255 - v), blue)))
    if r.fullrack and r.fullrack.get("boards"):  # the wing's recovery boards: the CJ-7's Tripo MAXTRAX, its clean orange
        from . import rack_gear
        B = r.fullrack["boards"]
        n = f"{r.name}_gear_boards"
        names += rack_gear.write_maps(Path(B["glb"]), n, d, B.get("tex", 2048))
        if B.get("albedo"):
            size = (B.get("tex", 2048),) * 2
            vp.write_tga(str(d / f"{n}__d.tga"), Image.open(B["albedo"]).convert("RGB").resize(size, Image.LANCZOS))
    if r.model_addons:                     # GLB model add-ons keep their own maps (model_addons.py)
        from . import model_addons
        names += model_addons.write_textures(r, d)
    if r.paint_sets:                       # made beforehand (e.g. paint_cc0.py): the body's own gloss, then each set
        P = r.paint_sets
        vp.write_tga(str(d / f"{r.name}_body__sh_d.tga"), Image.open(P["base_shading"]).convert("RGB"))
        names.append(f"{r.name}_body__sh_d")
        for s in P["sets"]:
            for key, suffix in (("albedo", "wt__d"), ("tint", "cc__d"), ("shading", "sh_d")):
                vp.write_tga(str(d / f"{r.name}_{s['skin']}_{suffix}.tga"), Image.open(s[key]).convert("RGB"))
                names.append(f"{r.name}_{s['skin']}_{suffix}")
    return names


def material_xml(r, addon: bool = False) -> str:
    shade = lambda p: f' ShadingMap="trucks/{r.name}_body__sh_d.tga"' if p == "body" and r.paint_sets else ""
    rows = "".join(
        f'\t<Material Name="{r.name}_{p}" AlbedoMap="trucks/{r.name}_{p}__d.tga" '
        f'NormalMap="trucks/{r.name}_{p}__n_d.tga"{shade(p)}{TWO_SIDED if p == "body" else ""} />\n'
        for p in ("body", "steel"))
    if r.chassis:
        rows += (f'\t<Material Name="{r.name}_chassis" AlbedoMap="trucks/{r.name}_chassis__d.tga" '
                 f'NormalMap="trucks/{r.name}_chassis__n_d.tga" ShadingMap="trucks/{r.name}_chassis__sh_d.tga" />\n')
    if r.interior:                         # the modelled cab (recipe "interior", OREV 11-28)
        rows += (f'\t<Material Name="{r.name}_interior" AlbedoMap="trucks/{r.name}_interior__d.tga" '
                 f'NormalMap="trucks/{r.name}_interior__n_d.tga" ShadingMap="trucks/{r.name}_interior__sh_d.tga"'
                 + (f' EmissiveMap="trucks/{r.name}_interior__em_d.tga"' if r.interior.get("e") else "") + ' />\n')
    rows += (f'\t<Material Name="{r.name}_glass" AlbedoMap="trucks/{r.name}_glass__d_a.tga" '
             f'NormalMap="trucks/{r.name}_glass__n_d.tga" ShadingMap="trucks/{r.name}_glass__sh_d.tga" Blending="alpha" />\n')
    over = "" if not r.paint else (f'\t<MaterialOverrides>\n\t\t<MaterialOverride AlbedoMap="trucks/{r.name}_body_wt__d.tga" '
            f'MaterialColorType="THREE_COLORS" Name="{r.paint_skin}" TargetMaterialName="{r.name}_body" '
            f'TintMap="trucks/{r.name}_body_cc__d.tga" />\n\t</MaterialOverrides>\n')
    if r.paint_sets:                       # one override per set; a colour preset names the set it paints
        over = "\t<MaterialOverrides>\n" + "".join(
            f'\t\t<MaterialOverride AlbedoMap="trucks/{r.name}_{s["skin"]}_wt__d.tga" MaterialColorType="THREE_COLORS" '
            f'Name="{r.name}_{s["skin"]}" ShadingMap="trucks/{r.name}_{s["skin"]}_sh_d.tga" TargetMaterialName="{r.name}_body" '
            f'TintMap="trucks/{r.name}_{s["skin"]}_cc__d.tga" />\n' for s in r.paint_sets["sets"])
        from .art import scheme_skins                # paint schemes: same body maps under the scheme's own skin name
        over += "".join(
            f'\t\t<MaterialOverride AlbedoMap="trucks/{r.name}_{base}_wt__d.tga" MaterialColorType="THREE_COLORS" '
            f'Name="{r.name}_{n}" ShadingMap="trucks/{r.name}_{base}_sh_d.tga" TargetMaterialName="{r.name}_body" '
            f'TintMap="trucks/{r.name}_{base}_cc__d.tga" />\n' for n, base, _a in scheme_skins(r))
        from .art import CUSTOM_SKIN, custom_base    # custom paint: skin_00 = the tintable wrap set (see art.CUSTOM_SKIN)
        cb = custom_base(r)
        if cb:
            over += (f'\t\t<MaterialOverride AlbedoMap="trucks/{r.name}_{cb}_wt__d.tga" MaterialColorType="THREE_COLORS" '
                     f'Name="{CUSTOM_SKIN}" ShadingMap="trucks/{r.name}_{cb}_sh_d.tga" TargetMaterialName="{r.name}_body" '
                     f'TintMap="trucks/{r.name}_{cb}_cc__d.tga" />\n')
        if r.interior and r.interior.get("skins") is not None:
            # interior colour follows the paint preset (owner 11-29 08:29): one override per skin, EVERY skin (a skin with
            # no override keeps the last preset's colour, as the accents did 11-29); albedo swap + no-tint mask only
            skins = [s["skin"] for s in r.paint_sets["sets"]] + [n for n, _b, _a in scheme_skins(r)]
            def alb(sk):
                v = r.interior["skins"].get(sk)
                return f"{r.name}_interior_{v}__d" if v else f"{r.name}_interior__d"
            over += "".join(
                f'\t\t<MaterialOverride AlbedoMap="trucks/{alb(sk)}.tga" MaterialColorType="THREE_COLORS" '
                f'Name="{r.name}_{sk}" ShadingMap="trucks/{r.name}_interior__sh_d.tga" TargetMaterialName="{r.name}_interior" '
                f'TintMap="trucks/{r.name}_notint_cc__d.tga" />\n' for sk in skins)
            over += (f'\t\t<MaterialOverride AlbedoMap="trucks/{r.name}_interior__d.tga" MaterialColorType="THREE_COLORS" '
                     f'Name="{CUSTOM_SKIN}" ShadingMap="trucks/{r.name}_interior__sh_d.tga" TargetMaterialName="{r.name}_interior" '
                     f'TintMap="trucks/{r.name}_notint_cc__d.tga" />\n')
        over += "\t</MaterialOverrides>\n"
    head = "<CombineXMesh>" if addon else '<CombineXMesh Type="Truck">'     # stock addon meshes carry no Type
    return f'{head}\n{over}{rows}</CombineXMesh>\n'
