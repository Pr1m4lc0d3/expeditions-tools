"""Rock-light kit on this truck (owner 11-14: the CJ-7's rock lights on the Espolon too).

The pods, lights and five colours are the CJ-7 kit's (Toolkit/build_cj7_rock_lights.py: 2 in pods
on tabs, eight Ignition spot lights aimed at the ground, lens glow), mounted where the recipe says on
this truck's own frame. One mesh, five add-ons (white, amber, red, blue, green) in one empty socket.
The pods use the CJ-7 armor atlas (slot 4 = frosted lens), so its two textures ride in our pc pak.

Recipe "rock_lights": {"price", "mass", "kingpin_z", "tyre_r", "tyre_half_w",
  "wheels": [[x, y, |z|] front, [x, y, |z|] rear],
  "pods": [[name, mount (x, y, |z|), surface normal, aim, stem], ...]}   # left side, mirrored

    python -m truck_builder.rock_lights recipes/thunderbird_cc0.json            # build, convert, check
    python -m truck_builder.rock_lights recipes/thunderbird_cc0.json --install  # also into the installed paks
"""
from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

import numpy as np

from . import paths

COLOURS = ("white", "amber", "red", "blue", "green")


def _toolkit():
    paths.setup()
    import build_cj7_rock_lights as rl
    import cj7_armor_pack as ap
    import build_cj7_front_fenders as ff
    return rl, ap, ff


def _camel(name: str) -> str:
    return "".join(p[:1].upper() + p[1:] for p in name.split("_"))


def mesh_name(r) -> str:
    return f"{r.name}_rock_lights"


def socket(r) -> str:
    return f"{_camel(r.name)}RockLights"


def build_mesh(r) -> tuple[Path, list]:
    """pods built, tyre clearance checked, converted; (converted mesh, lights)"""
    rl, ap, ff = _toolkit()
    L = r.rock_lights
    rl.STEM = {p[0]: p[4] for p in L["pods"]}
    rl.WHEELS = [tuple(w) for w in L["wheels"]]
    rl.KINGPIN_Z, rl.TYRE_R, rl.TYRE_HALF_W = L["kingpin_z"], L["tyre_r"], L["tyre_half_w"]
    import build_cj7_hood_louver as hl
    m, lights = hl.Mesh(), []
    for name, M, nS, d, _stem in L["pods"]:
        d = rl.unit(d)
        f = rl.pod(m, name, M, nS, d)
        lights.append((name, f + d * 0.012, d))
    ff.mirror(m)
    lights += [(n + "_r", p * [1, 1, -1], d * [1, 1, -1]) for n, p, d in lights]
    rl.clearance(m)
    with tempfile.TemporaryDirectory() as td:
        npz = Path(td) / "rock_lights_parts.npz"
        m.save(npz)
        out = ap.convert(mesh_name(r), ap.export(npz, mesh_name(r)))
    return out, lights


def addon_xml(r, lights, key: str) -> str:
    rl, ap, _ff = _toolkit()
    L = r.rock_lights
    ui = rl.COLOURS[key][0]
    xml = ap.addon_xml(mesh_name(r), f"Rock Lights - {ui}",
                       f"Eight 2 in {ui.lower()} LED rock-light pods: one in each wheel well and four under the "
                       "frame rails, lighting the ground all round the truck. They come on with the engine and stay on.",
                       L.get("price", 650), L.get("mass", 4), socket(r), {})
    att = rl.attachments(lights, key).replace("BoneCabin_cdt", "ChassisBone_cdt")
    at = xml.index("\t<GameData")
    return xml[:at] + att + xml[at:]


def addons(r, mesh: Path, lights) -> tuple[str, dict[str, bytes], dict[str, bytes]]:
    """(socket block, main pak files, pc pak files)"""
    _rl, ap, _ff = _toolkit()
    import port_vehicle as pv
    block = (f'\t\t<AddonSockets>\n\t\t\t<Socket Names="{socket(r)}" Offset="(0; 0; 0)" '
             f'ParentFrame="ChassisBone_cdt" />\n\t\t</AddonSockets>\n')
    main = {f"prebuild/meshes/trucks_{mesh_name(r)}": mesh.read_bytes()}
    for k in COLOURS:
        main[f"classes/trucks/{r.name}_tuning/{r.name}_rock_lights_{k}.xml"] = addon_xml(r, lights, k).encode("utf-8")
    pc = {}
    with tempfile.TemporaryDirectory() as tmp:
        skin, pcts = Path(tmp) / "skin", Path(tmp) / "pct"
        ap.write_textures(skin)
        n, failed = pv.encode_textures(str(skin), str(pcts))
        if n != 2 or failed:
            raise SystemExit(f"rock lights: texture encode {n} made, failed {failed}")
        for f in pcts.glob("*.pct"):
            pc[f"prebuild/textures/pct/{f.name}"] = f.read_bytes()
    return block, main, pc


def install_into(r) -> None:
    """add the kit to the installed paks without a full rebuild (game closed)"""
    paths.setup()
    import vehicle_pak as vp
    import build_cj7_rear_bumper as rear
    if rear.game_running():
        raise SystemExit("Expeditions.exe is running: close the game first")
    mesh, lights = build_mesh(r)
    block, main_files, pc_files = addons(r, mesh, lights)
    d = Path.home() / "Documents/My Games/Expeditions/base/Mods/.modio/mods" / str(r.mod_id)
    main_pak, pc_pak = d / f"{r.name}.pak", d / "pc.pak"
    m = vp.read_pak(str(main_pak))
    ck = f"classes/trucks/{r.name}.xml"
    xml = m[ck].decode("utf-8")
    if f'Names="{socket(r)}"' not in xml:
        at = xml.rfind("\n", 0, xml.find("</GameData>")) + 1
        xml = xml[:at] + block + xml[at:]
    if not vp.balanced_tags(xml):
        raise SystemExit("truck XML does not balance -- not writing")
    m[ck] = xml.encode("utf-8")
    m.update(main_files)
    p = vp.read_pak(str(pc_pak)); p.update(pc_files)
    vp.write_pak(str(main_pak), m); vp.validate_pak(str(main_pak))
    vp.write_pak(str(pc_pak), p); vp.validate_pak(str(pc_pak))
    print(f"installed {socket(r)} + {len(COLOURS)} colours into {d}")


def main() -> int:
    from .recipe import load
    r = load(sys.argv[1])
    if "--install" in sys.argv:
        install_into(r)
    else:
        mesh, lights = build_mesh(r)
        for n, p, d in lights[:4]:
            print(f"  {n:12s} light at {np.round(p, 3)} aim {np.round(d, 2)}")
        print(f"converted {mesh}; pass --install to add it to the installed truck")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
