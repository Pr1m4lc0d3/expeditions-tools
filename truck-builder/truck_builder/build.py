"""Build a truck from its recipe.

    python -m truck_builder.build recipes/wanderer.json --out <folder>    # build and pack there
    python -m truck_builder.build recipes/wanderer.json --install         # and install as a local mod
"""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from . import art, fbx, gates, gear, layout, paths, recipe, textures, truck_xml

paths.setup()
from saber import convert, gamepaths  # noqa: E402

BLENDER_SCRIPT = Path(__file__).with_name("chassis_blender.py")


def _pieces(r) -> tuple:
    """the body's own pieces exported as addons: the bumpers, and with tube fenders the stock flares too
    (owner 11-15: the flares stay a choice beside the tube fenders, in the same socket)"""
    return gear.BUMPER_PIECES + (("flares",) if r.tube_fenders else ())


def spec(r, out: Path) -> dict:
    """What the Blender script reads."""
    ns = layout.nodes(r)
    struts = layout.struts(r)
    return {"nodes": ns, "out": str(out), "at": {n["name"]: n["at"] for n in ns},
            "body_glb": str(r.body_glb), "cut_cab": r.cut_cab, "build_dash": r.build_dash, "build_nerf": r.build_nerf,
            "build_rear_bumper": r.build_rear_bumper, "top": r.top, "glass_part": r.glass_part, "glass_cut": r.glass_cut, "glass_solid": r.glass_solid, "mirrors": r.mirrors, "interior": r.interior, "mat_interior": f"{r.name}_interior", "glass_outside": r.glass_outside, "glass_keep_uv": bool(r.glass_tex), "windshield": r.windshield, "cage": r.cage, "rack": r.rack, "fullrack": r.fullrack, "rocker": r.rocker, "well_wall": r.well_wall, "body_length": r.body_length, "body_chunks": r.body_chunks, "body_skin_mask": r.body_skin_mask,
            "check_floor": r.check_floor, "bumper_worn": r.bumper_worn,
            "cab_dx": r.cab_dx, "cab_dz": r.cab_dz, "cab_ys": r.cab_ys, "glass_fit": r.glass_fit,
            "mat_body": f"{r.name}_body", "mat_steel": f"{r.name}_steel", "mat_chassis": f"{r.name}_chassis", "chassis": r.chassis, "mat_glass": f"{r.name}_glass",
            "corner_bones": layout.CORNER_BONES if r.independent else None,
            "steer_bones": layout.STEER_BONES if r.independent else None,
            "sb": r.sb, "edge": r.edge, "floor": r.floor,
            "cells": {k: textures.cell_uv(i) for i, k in enumerate(r.palette)},
            "ch_zones": r.ch_zones, "shaft_a": r.shaft_a, "shaft_ra": r.shaft_ra,
            "rail_top": r.rail_top, "rail_depth": r.rail_depth, "rail_y": r.rail_y,
            "cross": r.cross, "nerf": r.nerf, "coilover": r.coilover, "link_z": r.link_z,
            "struts": struts, "shafts": [s for s in struts if s["name"].startswith("Shaft")],
            "links": [s for s in struts if s["name"].startswith("Link")], "coil_z": r.coil_z, "shock_z": r.shock_z,
            "bumper_r": r.bumper_r, "tail": r.tail, "rear_door_seals": r.rear_door_seals,
            "rusty_glass": r.rusty_glass, "rear_door": r.rear_door, "tail_lamps": r.tail_lamps,
            "hub_y": r.hub_y, "hub_f_x": r.hub_f_x, "hub_r_x": r.hub_r_x, "track": r.track, "rail_x": r.rail_x}


def build(r) -> Path:
    """Meshes, textures and conversion. Returns the converted mesh."""
    media = gamepaths.media_root("expeditions")
    out = media / "meshes" / "trucks" / f"{r.name}.fbx"
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        sp = Path(tmp) / "spec.json"
        data = spec(r, out)
        top_fbx = media / "meshes" / "trucks" / "tuning" / f"{r.name}_roof.fbx"
        if r.top:
            top_fbx.parent.mkdir(parents=True, exist_ok=True)
            data["top_out"] = str(top_fbx)
        rack_fbx = media / "meshes" / "trucks" / "tuning" / f"{r.name}_rack.fbx"
        carrier_fbx = media / "meshes" / "trucks" / "tuning" / f"{r.name}_carrier.fbx"
        spare_fbx = media / "meshes" / "trucks" / "tuning" / f"{r.name}_spare.fbx"
        if r.model_addons:                     # GLB models as add-ons (model_addons.py, owner 11-22)
            from . import model_addons
            data["model_addons"] = model_addons.blender_spec(r, media)
        if r.bumper_addons:                    # the bumper pieces, each its own addon (gear.bumpers)
            data["piece_out"] = {k: str(media / "meshes" / "trucks" / "tuning" / f"{r.name}_{k}.fbx")
                                 for k in _pieces(r)}
        if r.carrier:
            data["carrier_out"] = str(carrier_fbx)
            if r.carrier.get("spare"):
                from . import spare
                # one spare per tyre size the carrier offers (spare.sizes), each its own mesh
                data["spares"] = [{**spare.prepare(r, Path(tmp), npz_dir=Path(tmp), radius=R, tag=t),
                                   "out": str(spare_fbx.with_name(f"{r.name}_spare{t}.fbx"))} for R, t in spare.sizes(r)]
            sp.write_text(json.dumps(data), encoding="utf-8")
        lightbar_fbx = media / "meshes" / "trucks" / "tuning" / f"{r.name}_lightbar.fbx"
        cage_fbx = media / "meshes" / "trucks" / "tuning" / f"{r.name}_cage.fbx"
        if r.cage and r.cage.get("addon"):
            data["cage_out"] = str(cage_fbx)
        if r.rocker and r.rocker.get("addon"):
            data["rocker_out"] = str(media / "meshes" / "trucks" / "tuning" / f"{r.name}_rocker.fbx")
        if r.rack:
            data["rack_out"] = str(rack_fbx)
            if r.rack.get("lightbar") is not None:
                data["lightbar_out"] = str(lightbar_fbx)
            if r.rack.get("gear"):
                from . import rack_gear
                data["rack_gear"] = rack_gear.blender_spec(r, media)
        fullrack_fbx = media / "meshes" / "trucks" / "tuning" / f"{r.name}_fullrack.fbx"
        if r.fullrack:
            data["fullrack_out"] = str(fullrack_fbx)
            if r.fullrack.get("lightbar") is not None:
                data["fullrack_lightbar_out"] = str(fullrack_fbx.with_name(f"{r.name}_fullrack_lightbar.fbx"))
            from . import fullrack
            data.update(fullrack.blender_data(r, media))     # its Cargo Deck, tent and supply slots
        tubefenders_fbx = media / "meshes" / "trucks" / "tuning" / f"{r.name}_tubefenders.fbx"
        if r.tube_fenders:                     # the tube fenders (tubework/fender_addon.py, owner 11-15)
            from .tubework import fender_addon
            data["tube_fenders_npz"] = str(fender_addon.write_parts(r, Path(tmp) / "tube_fenders.npz"))
            data["tube_fenders_out"] = str(tubefenders_fbx)
        sp.write_text(json.dumps(data), encoding="utf-8")
        run = subprocess.run([str(gamepaths.blender()), "-b", "--factory-startup", "-P", str(BLENDER_SCRIPT), "--", str(sp)],
                             capture_output=True, text=True, timeout=600)
        if run.returncode or not out.is_file() or "OBJECTS" not in run.stdout:
            print(run.stdout[-3000:], run.stderr[-2000:])
            raise SystemExit("Blender export failed")
    fbx.reroot_fbx(out)
    out.with_suffix(".xml").write_text(textures.material_xml(r), encoding="utf-8")
    textures.write_textures(r, media)
    if r.ghost and not r.ghost.get("mesh"):           # our own ghost model, on the truck's steel maps (ghost.py)
        from . import ghost
        r.ghost_mesh = ghost.build(r, media, gamepaths.blender())
    res = convert.convert(r.name, "trucks", game="expeditions")
    if not res["ok"]:
        print("\n".join(convert.interesting(res["log"])) or res["log"][-3000:])
        raise SystemExit(f"converter refused the mesh (code {res['code']})")
    print(f"converted: {Path(res['output']).name} {res['size']:,} B")
    for var, VM in (r.variant_meshes or {}).items():
        vout = out.with_name(f"{r.name}_{var}.fbx")
        # the truck again on another chassis model; the add-on outputs are left out (they are already written)
        d2 = {k: v for k, v in data.items() if k != "model_addons" and not k.endswith("_out")}
        with tempfile.TemporaryDirectory() as tmp2:
            sp2 = Path(tmp2) / "spec.json"
            sp2.write_text(json.dumps(dict(d2, out=str(vout), chassis=VM["chassis"])), encoding="utf-8")
            run2 = subprocess.run([str(gamepaths.blender()), "-b", "--factory-startup", "-P", str(BLENDER_SCRIPT), "--", str(sp2)],
                                  capture_output=True, text=True, timeout=600)
            if run2.returncode or not vout.is_file() or "OBJECTS" not in run2.stdout:
                print(run2.stdout[-3000:], run2.stderr[-2000:])
                raise SystemExit(f"Blender export failed (variant {var})")
        fbx.reroot_fbx(vout)
        vout.with_suffix(".xml").write_text(textures.material_xml(r), encoding="utf-8")
        vr = convert.convert(f"{r.name}_{var}", "trucks", game="expeditions")
        if not vr["ok"]:
            print(chr(10).join(convert.interesting(vr["log"])) or vr["log"][-3000:])
            raise SystemExit(f"converter refused the {var} mesh (code {vr['code']})")
        Path(VM["mesh_out"]).write_bytes(Path(vr["output"]).read_bytes())
        print(f"converted: {Path(vr['output']).name} {vr['size']:,} B (variant {var}, cached {vr.get('cached')})")
        for f_ in (vout, vout.with_suffix(".xml")):               # no litter in Media
            if f_.is_file():
                f_.unlink()
    if r.top:
        top_fbx.with_suffix(".xml").write_text(textures.material_xml(r, addon=True), encoding="utf-8")
        tr = convert.convert(f"{r.name}_roof", "trucks/tuning", game="expeditions")
        if not tr["ok"]:
            print("\n".join(convert.interesting(tr["log"])) or tr["log"][-3000:])
            raise SystemExit(f"converter refused the top (code {tr['code']})")
        r.top_mesh = Path(tr["output"])
        if not gates.mesh_has_material(r.top_mesh.read_bytes(), f"{r.name}_body"):
            raise SystemExit("the top converted with no material: the game would not draw it")
        print(f"converted: {r.top_mesh.name} {tr['size']:,} B")
    if r.rocker and r.rocker.get("addon"):
        rk_fbx = media / "meshes" / "trucks" / "tuning" / f"{r.name}_rocker.fbx"
        rk_fbx.with_suffix(".xml").write_text(textures.material_xml(r, addon=True), encoding="utf-8")
        kk = convert.convert(f"{r.name}_rocker", "trucks/tuning", game="expeditions")
        if not kk["ok"]:
            print("\n".join(convert.interesting(kk["log"])) or kk["log"][-3000:])
            raise SystemExit(f"converter refused the rockers (code {kk['code']})")
        r.rocker_mesh = Path(kk["output"])
        if not gates.mesh_has_material(r.rocker_mesh.read_bytes(), f"{r.name}_steel"):
            raise SystemExit("the rockers converted with no material: the game would not draw them")
        print(f"converted: {r.rocker_mesh.name} {kk['size']:,} B")
    if r.cage and r.cage.get("addon"):
        cage_fbx = media / "meshes" / "trucks" / "tuning" / f"{r.name}_cage.fbx"
        cage_fbx.with_suffix(".xml").write_text(textures.material_xml(r, addon=True), encoding="utf-8")
        cr = convert.convert(f"{r.name}_cage", "trucks/tuning", game="expeditions")
        if not cr["ok"]:
            print("\n".join(convert.interesting(cr["log"])) or cr["log"][-3000:])
            raise SystemExit(f"converter refused the cage (code {cr['code']})")
        r.cage_mesh = Path(cr["output"])
        if not gates.mesh_has_material(r.cage_mesh.read_bytes(), f"{r.name}_steel"):
            raise SystemExit("the cage converted with no material: the game would not draw it")
        print(f"converted: {r.cage_mesh.name} {cr['size']:,} B")
    if r.rack:
        rack_fbx.with_suffix(".xml").write_text(textures.material_xml(r, addon=True), encoding="utf-8")
        kr = convert.convert(f"{r.name}_rack", "trucks/tuning", game="expeditions")
        if not kr["ok"]:
            print("\n".join(convert.interesting(kr["log"])) or kr["log"][-3000:])
            raise SystemExit(f"converter refused the rack (code {kr['code']})")
        r.rack_mesh = Path(kr["output"])
        if not gates.mesh_has_material(r.rack_mesh.read_bytes(), f"{r.name}_steel"):
            raise SystemExit("the rack converted with no material: the game would not draw it")
        print(f"converted: {r.rack_mesh.name} {kr['size']:,} B")
        if r.rack.get("lightbar") is not None:
            lb_fbx = media / "meshes" / "trucks" / "tuning" / f"{r.name}_lightbar.fbx"
            lb_fbx.with_suffix(".xml").write_text(textures.material_xml(r, addon=True), encoding="utf-8")
            lr = convert.convert(f"{r.name}_lightbar", "trucks/tuning", game="expeditions")
            if not lr["ok"]:
                print("\n".join(convert.interesting(lr["log"])) or lr["log"][-3000:])
                raise SystemExit(f"converter refused the light bar (code {lr['code']})")
            r.lightbar_mesh = Path(lr["output"])
            r.lightbar_points = json.loads(Path(str(lb_fbx) + ".json").read_text())
            print(f"converted: {r.lightbar_mesh.name} {lr['size']:,} B")
        if r.rack.get("gear"):                 # the rack's gear: a mesh per slot and item (rack_gear.py)
            from . import rack_gear
            r.gear_meshes = {}
            for i in range(4):
                for k in r.rack["gear"]["items"]:
                    base = rack_gear.mesh_name(r, i, k)
                    fx = media / "meshes" / "trucks" / "tuning" / f"{base}.fbx"
                    fx.with_suffix(".xml").write_text(f"<CombineXMesh>\n{rack_gear.material_rows(r, k)}</CombineXMesh>\n", encoding="utf-8")
                    gr = convert.convert(base, "trucks/tuning", game="expeditions")
                    if not gr["ok"]:
                        print("\n".join(convert.interesting(gr["log"])) or gr["log"][-3000:])
                        raise SystemExit(f"converter refused the rack gear {base} (code {gr['code']})")
                    if not gates.mesh_has_material(Path(gr["output"]).read_bytes(), rack_gear.material(r, k)):
                        raise SystemExit(f"the rack gear {base} converted with no material: the game would not draw it")
                    r.gear_meshes[(i, k)] = Path(gr["output"])
            print(f"converted: {len(r.gear_meshes)} rack gear meshes")
    if r.model_addons:
        from . import model_addons
        model_addons.convert_all(r, media)
    if r.bumper_addons:
        r.piece_meshes = {}
        for k in _pieces(r):
            fx = media / "meshes" / "trucks" / "tuning" / f"{r.name}_{k}.fbx"
            fx.with_suffix(".xml").write_text(textures.material_xml(r, addon=True), encoding="utf-8")
            pr = convert.convert(f"{r.name}_{k}", "trucks/tuning", game="expeditions")
            if not pr["ok"]:
                print("\n".join(convert.interesting(pr["log"])) or pr["log"][-3000:])
                raise SystemExit(f"converter refused the {k} bumper (code {pr['code']})")
            if not gates.mesh_has_material(Path(pr["output"]).read_bytes(), f"{r.name}_body"):
                raise SystemExit(f"the {k} bumper converted with no material: the game would not draw it")
            r.piece_meshes[k] = Path(pr["output"])
            print(f"converted: {r.piece_meshes[k].name} {pr['size']:,} B")
    if r.carrier:
        from . import spare
        conv = [("carrier", f"{r.name}_carrier", textures.material_xml(r, addon=True), f"{r.name}_body")]
        if r.carrier.get("spare"):
            with tempfile.TemporaryDirectory() as td:          # its materials only; the textures go with the truck's
                mats = spare.prepare(r, Path(td))["materials"]
            for _R, t in spare.sizes(r):
                conv.append((f"spare{t}", f"{r.name}_spare{t}", f"<CombineXMesh>\n{spare.material_rows(r, mats)}</CombineXMesh>\n", mats[0]["name"]))
        for key, base, mxml, must in conv:
            fx = media / "meshes" / "trucks" / "tuning" / f"{base}.fbx"
            fx.with_suffix(".xml").write_text(mxml, encoding="utf-8")
            cr = convert.convert(base, "trucks/tuning", game="expeditions")
            if not cr["ok"]:
                print("\n".join(convert.interesting(cr["log"])) or cr["log"][-3000:])
                raise SystemExit(f"converter refused the {key} (code {cr['code']})")
            setattr(r, f"{key}_mesh", Path(cr["output"]))
            if not gates.mesh_has_material(Path(cr["output"]).read_bytes(), must):
                raise SystemExit(f"the {key} converted with no material: the game would not draw it")
            print(f"converted: {Path(cr['output']).name} {cr['size']:,} B")
    if r.fullrack:                             # the full-size rack (fullrack.py), the short rack's alternative
        fullrack_fbx.with_suffix(".xml").write_text(textures.material_xml(r, addon=True), encoding="utf-8")
        fr = convert.convert(f"{r.name}_fullrack", "trucks/tuning", game="expeditions")
        if not fr["ok"]:
            print("\n".join(convert.interesting(fr["log"])) or fr["log"][-3000:])
            raise SystemExit(f"converter refused the full rack (code {fr['code']})")
        r.fullrack_mesh = Path(fr["output"])
        if not gates.mesh_has_material(r.fullrack_mesh.read_bytes(), f"{r.name}_steel"):
            raise SystemExit("the full rack converted with no material: the game would not draw it")
        print(f"converted: {r.fullrack_mesh.name} {fr['size']:,} B")
        if r.fullrack.get("lightbar") is not None:
            fullrack_fbx.with_name(f"{r.name}_fullrack_lightbar.xml").write_text(textures.material_xml(r, addon=True), encoding="utf-8")
            fl = convert.convert(f"{r.name}_fullrack_lightbar", "trucks/tuning", game="expeditions")
            if not fl["ok"]:
                print("\n".join(convert.interesting(fl["log"])) or fl["log"][-3000:])
                raise SystemExit(f"converter refused the full rack's light bar (code {fl['code']})")
            r.fullrack_lightbar_mesh = Path(fl["output"])
            print(f"converted: {r.fullrack_lightbar_mesh.name} {fl['size']:,} B")
        from . import fullrack
        fullrack.convert_gear(r, media)                # its Cargo Deck, tent and supply slots
    if r.tube_fenders:                         # the tube fenders, their own addon
        tubefenders_fbx.with_suffix(".xml").write_text(textures.material_xml(r, addon=True), encoding="utf-8")
        tf = convert.convert(f"{r.name}_tubefenders", "trucks/tuning", game="expeditions")
        if not tf["ok"]:
            print("\n".join(convert.interesting(tf["log"])) or tf["log"][-3000:])
            raise SystemExit(f"converter refused the tube fenders (code {tf['code']})")
        r.tube_fenders_mesh = Path(tf["output"])
        if not gates.mesh_has_material(r.tube_fenders_mesh.read_bytes(), f"{r.name}_steel"):
            raise SystemExit("the tube fenders converted with no material: the game would not draw them")
        print(f"converted: {r.tube_fenders_mesh.name} {tf['size']:,} B")
    return Path(res["output"])


def pack(r, mesh: Path, dest: Path) -> None:
    """Both paks into dest, through the same sound and gear steps as an installed mod."""
    import port_vehicle as pv
    import vehicle_pak as vp
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        names = textures.write_textures(r, tmp / "skin")
        # pct cache keyed on the TGA's bytes + name (11-29: every build re-encoded all ~400 textures, ~45 min, though only a
        # few had changed; the converter is deterministic, port_vehicle.self_test): hits are copied, only new TGAs encode
        import hashlib, os, shutil
        cache = Path(os.environ.get("TRUCK_PCT_CACHE", r"F:\Expeditions\Toolkit\cache\pct")); cache.mkdir(parents=True, exist_ok=True)
        tdir, pctd = tmp / "skin" / "textures" / "trucks", tmp / "pct"; pctd.mkdir(parents=True, exist_ok=True)
        hits, pending = 0, {}
        for tga in sorted(tdir.glob("*.tga")):
            # key = TGA bytes AND name: the encoder picks its settings from the name (11-29 MEASURED: body__sh_d and
            # steel_sh_d come from byte-identical TGAs, yet body__sh_d encodes WITH mips and steel_sh_d WITHOUT; a
            # bytes-only key handed the body the mip-less copy). One entry per texture name.
            h = f"{hashlib.sha1(tga.read_bytes()).hexdigest()}_{tga.stem}"
            if (cache / f"{h}.pct").is_file():
                shutil.copyfile(cache / f"{h}.pct", pctd / f"trucks_{tga.stem}.pct"); tga.unlink(); hits += 1
            else:
                pending[tga.stem] = h
        print(f"      textures: {hits} from the cache, {len(pending)} to encode", flush=True)
        n, failed = pv.encode_textures(str(tmp / "skin"), str(pctd), timeout=1500) if pending else (0, [])   # a 4K body takes minutes
        for stem, h in pending.items():
            if (pctd / f"trucks_{stem}.pct").is_file():
                shutil.copyfile(pctd / f"trucks_{stem}.pct", cache / f"{h}.pct")
        n += hits
        if n != len(names) or failed:
            raise SystemExit(f"texture encode: {n} made, failed {failed}")
        xml = truck_xml.fit(r.truck_xml.read_text(encoding="utf-8"), r)
        if r.ghost:
            from . import ghost
            xml = ghost.patch_truck(xml, r)
        susp = truck_xml.springs(truck_xml.rename(r.suspension_xml.read_text(encoding="utf-8"), r), r.springs)
        sockets, addons, notes = "", {}, []
        if r.gear:
            sockets, addons = gear.stock_bumpers(r)
            xml, gear_socks, gear_files, notes = gear.expedition_gear(r, xml)
            sockets += gear_socks
            addons.update(gear_files)
        if r.top:
            block, top_files = gear.removable_top(r)
            sockets += block
            addons.update(top_files)
        if r.rocker and r.rocker.get("addon"):
            block, rk_files = gear.rockers(r)
            sockets += block
            addons.update(rk_files)
        if r.cage and r.cage.get("addon"):
            block, cage_files = gear.roll_cage(r)
            sockets += block
            addons.update(cage_files)
        if r.rack:
            block, rack_files = gear.roof_rack(r)
            sockets += block
            addons.update(rack_files)
            if r.rack.get("lightbar") is not None:
                block, lb_files = gear.light_bar(r)
                sockets += block
                addons.update(lb_files)
            if r.rack.get("gear"):
                from . import rack_gear
                block, g_files = rack_gear.addons(r, r.gear_meshes)
                sockets += block
                addons.update(g_files)
        if r.fullrack:
            from . import fullrack
            block, f_files = fullrack.addons(r)
            sockets += block
            addons.update(f_files)
        if r.tube_fenders:
            from .tubework import fender_addon
            block, t_files = fender_addon.addons(r)
            sockets += block
            addons.update(t_files)
        if r.model_addons:
            from . import model_addons
            block, m_files = model_addons.addons(r)
            sockets += block
            addons.update(m_files)
        if r.outfit:
            from . import outfit
            block, o_files = outfit.addons(r)
            sockets += block
            addons.update(o_files)
        if r.bumper_addons:
            block, b_files = gear.bumpers(r)
            sockets += block
            addons.update(b_files)
        if r.carrier:
            block, c_files = gear.carrier(r)
            sockets += block
            addons.update(c_files)
        if r.powertrain:
            from . import powertrain
            xml, block, p_files = powertrain.apply(r, xml)
            sockets += block
            addons.update(p_files)
        pc_extra = {}
        if r.wheel_sets:
            from . import wheel_sets
            xml = wheel_sets.patch_truck(xml, r.wheel_sets)
            w_main, pc_extra = wheel_sets.copy(r.wheel_sets, vp)
            addons.update(w_main)
        if r.rock_lights:
            from . import rock_lights
            rl_mesh, rl_lights = rock_lights.build_mesh(r)
            block, rl_main, rl_pc = rock_lights.addons(r, rl_mesh, rl_lights)
            sockets += block
            addons.update(rl_main)
            pc_extra.update(rl_pc)
        if r.sound_files:                      # own sounds: 16-bit PCM wav (48 kHz mono = the Bronco's, proven)
            src = Path(r.sound_files["src"])
            wavs = sorted(src.glob("*.wav"))
            if not wavs:
                raise SystemExit(f"sound_files: no .wav in {src}")
            pc_extra.update({f"sounds/{r.sound_files['folder']}/{w.name}": w.read_bytes() for w in wavs})
            print(f"   sounds: {len(wavs)} wav from {src}")
        xml, pics, ui_notes = art.ui_images(r, xml)
        addons.update(pics)
        for note in ui_notes + notes:
            print("  ", note)
        at = xml.rfind("\n", 0, xml.find("</GameData>")) + 1
        xml = xml[:at] + sockets + xml[at:]
        if not vp.balanced_tags(xml) or not vp.balanced_tags(susp):
            raise SystemExit("truck or suspension XML does not balance")
        main, pc = dest / f"{r.name}.pak", dest / "pc.pak"
        vp.write_pak(str(main), {f"classes/trucks/{r.name}.xml": xml.encode("utf-8"),
                                 f"classes/suspensions/s_{r.name}.xml": susp.encode("utf-8"),
                                 f"prebuild/meshes/trucks_{r.name}": mesh.read_bytes(),
                                 **({f"prebuild/meshes/env_engine_{r.name}": r.ghost_mesh.read_bytes()}
                                    if getattr(r, "ghost_mesh", None) else {}),
                                 **({f"classes/customization_presets/{r.name}_customization_preset.xml":
                                     art.presets_xml(r).encode("utf-8")} if r.paint or r.paint_sets else {}), **addons})
        vp.write_pak(str(pc), {**pc_extra, **{f"prebuild/textures/pct/{f.name}": f.read_bytes()
                                              for f in (tmp / "pct").glob("*.pct")}})
        vp.validate_pak(str(main))
        vp.validate_pak(str(pc))
        clash_gate(r, xml, mesh.read_bytes(), main)
    pv.install_sounds(str(dest))
    pv.install_features(str(dest))


def clash_gate(r, xml: str, mesh: bytes, main: Path) -> None:
    """Every tyre size the truck offers, swept up, down and through full lock against the body (clash.py)."""
    from . import clash
    lines, bad, warn = clash.check(xml, mesh, [main])
    print("wheel clash sweep (room above the tyre at its set position):")
    for line in lines:
        print("  ", line)
    for w in warn:
        print("   WARN", w)
    if bad:
        why = (r.clash or {}).get("accepted")
        if not why:
            raise SystemExit("NOT INSTALLING: tyre inside the body:\n  " + "\n  ".join(bad)
                             + '\n(if this is truly fine on this truck, the recipe needs "clash": {"accepted": "<why>"})')
        print(f"   ACCEPTED by the recipe ({why}):", *bad, sep="\n     ")


def install(r, packed: Path) -> None:
    import port_vehicle as pv
    from .tubework import guard
    if guard.game_running():                       # checked again: the build takes minutes
        raise guard.GuardError("NOT INSTALLING: Expeditions.exe started during the build. Close it and install again.")
    snap = guard.snapshot(Path(pv.MODIO) / str(r.mod_id))
    dest = pv.install(r.mod_id, str(packed / f"{r.name}.pak"), str(packed / "pc.pak"), r.ui_name)
    print(f"installed into {dest}")
    for line in guard.after_install(r, snap, Path(dest)):
        print("guard:", line)
    if snap:
        print(f"guard: backup kept in {next(iter(snap.values()))[0].parent} until the in-game check")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("recipe")
    ap.add_argument("--out", help="folder for the finished paks")
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--from-packed", help="install the paks an earlier --out run left in this folder (no rebuild: the "
                    "game only has to be closed for the install itself, owner 11-22)")
    a = ap.parse_args()
    if a.from_packed:
        r = recipe.load(a.recipe, measured=True)
        from .tubework import guard
        for line in guard.before(r):
            print("guard:", line)
        install(r, Path(a.from_packed))
        return 0
    if not a.out and not a.install:
        ap.error("give --out, --install or both")
    r = recipe.load(a.recipe, measured=True)
    from .tubework.pieces import roof_rack           # a rack designed from an order (Tubeworks, owner 11-17)
    for k, v in (roof_rack.apply(r) or {}).items():
        print(f"rack {k}: {v}")
    if a.install:                                  # Tubeworks guard: game closed, every piece OK'd (tubework/guard.py)
        from .tubework import guard
        for line in guard.before(r):
            print("guard:", line)
    mesh = build(r)
    gates.verify(r, mesh)
    with tempfile.TemporaryDirectory() as tmp:
        packed = Path(a.out or tmp)
        pack(r, mesh, packed)
        if a.install:
            install(r, packed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
