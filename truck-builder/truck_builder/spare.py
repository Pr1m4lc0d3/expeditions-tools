"""A spare wheel made from one of the game's own tyres and rims (owner 11-12, the Espolon).

Its geometry is decoded from the game's wheel meshes (saber/stock_mesh.py) and its textures from
the editor's DDS copies, then all of it ships as our own mesh and our own textures: an addon that
points at a vanilla mesh froze the game (CJ-7 rear bumper, 11-11). It hangs on the carrier as a
gear slot (one wheel repair), as the Jeep's spare does.

Recipe "carrier": {..., "spare": {"wheel": "heavy_mudtires_single_2", "radius": 0.457,
"hub": [x, y, z], "axis": [x, y, z]}} in export space: the centre of the carrier hub's face, where
the rim's inner face sits, and the wheel's outward axle (the hub's own axis).
"""
from __future__ import annotations

import io
import struct
import zipfile
from pathlib import Path

import numpy as np

from . import paths

paths.setup()
from saber import gamepaths  # noqa: E402
from saber.stock_mesh import blocks  # noqa: E402

PAKS = Path(r"D:/Games/ExpeditionsAMudRunnerGame/preload/paks/client")


def material_rows(r, mats) -> str:
    return "".join(f'\t<Material Name="{m["name"]}" AlbedoMap="trucks/{m["AlbedoMap"]}.tga" '
                   f'NormalMap="trucks/{m["NormalMap"]}.tga" ShadingMap="trucks/{m["ShadingMap"]}.tga" />\n' for m in mats)


def _textures_of(blob: bytes) -> dict:
    import re
    n = struct.unpack_from("<I", blob, 0)[0]
    xml = blob[4:4 + n].decode("utf-8", "replace")
    return dict(re.findall(r'(AlbedoMap|NormalMap|ShadingMap)="trucks/([^"]+)\.tga"', xml))


def sizes(r) -> list[tuple[float, str]]:
    """(radius, name suffix) of every spare the carrier offers. Recipe carrier.spare.sizes lists the
    radii (owner 11-15: the spare should match the fitted tyres; the engine can't follow the fitted
    wheel, so each tyre size is its own spare add-on, all on the carrier's one slot). The first size
    keeps the plain names (the save has it fitted); the others are named by their size in inches."""
    S = r.carrier["spare"]
    radii = S.get("sizes") or [S["radius"]]
    return [(R, "" if i == 0 else f"_{inches(R)}in") for i, R in enumerate(radii)]


def inches(R: float) -> int:
    return round(2 * R / 0.0254)


def prepare(r, out: Path, npz_dir: Path | None = None, radius: float | None = None, tag: str = "") -> dict:
    """the wheel's materials, its textures written as TGA files into out; with npz_dir, also an npz
    of the placed wheel (radius, default the recipe's) for the Blender stage"""
    from PIL import Image
    import vehicle_pak as vp
    S = r.carrier["spare"]
    R = radius or S["radius"]
    shared = zipfile.ZipFile(PAKS / "shared.pak")
    editor = zipfile.ZipFile(PAKS / "editor.pak")
    Ps, Fs, UVs, Ms, mats, base = [], [], [], [], [], 0
    for slot, kind in enumerate(("tire", "rim")):
        blob = shared.read(f"[meshes]/wheels_{kind}_{S['wheel']}")
        tex = _textures_of(blob)
        files = {}
        for key, suffix in (("AlbedoMap", "__d_a"), ("NormalMap", "__n_d"), ("ShadingMap", "__sh_d")):
            stem = tex[key]                                   # e.g. cat_745c_wheel__d_a
            im = Image.open(io.BytesIO(editor.read(f"[textures]/dds/trucks_{stem}.dds")))
            im.load()
            name = f"{r.name}_spare_{kind}{suffix}"
            vp.write_tga(str(out / f"{name}.tga"), im.convert("RGBA") if suffix == "__d_a" else im.convert("RGB"),
                         **({"alpha_from_image": True} if suffix == "__d_a" else {}))
            files[key] = name
        mats.append({"name": f"{r.name}_spare_{kind}", **files})
        for b in blocks(blob):
            P = b.positions
            # local: x, y in the wheel's plane, z its axle; the outer face is +z
            Ps.append(P); Fs.append(b.faces + base); UVs.append(b.uv); Ms.append(np.full(len(b.faces), slot))
            base += len(P)
    P = np.vstack(Ps)
    # the rim's inner face sits flat on the carrier hub, the axle along the hub's own axis (measured off
    # the model's spare, rim and hub: back and up 25 deg, so the wheel leans toward the front, owner 11-12).
    # A rotation, not a mirror: local z -> out (the axis), x -> right, y -> up the tilted face; det +1
    # keeps every face wound outward (a mirror turned the wheel inside out, render 11-12)
    out_ = np.asarray(S["axis"], float); out_ /= np.linalg.norm(out_)
    right = np.array([0.0, -1.0, 0.0])
    upf = np.cross(out_, right)
    # the game wheel's dished outer face is its -z side (render 11-12: +z put the dish toward the car):
    # turned half round about its vertical (-x, y, -z), still a rotation
    inner = P[:, 2].max()
    F0 = np.asarray(S["hub"], float)
    W = F0 + np.outer((inner - P[:, 2]) * R, out_) + np.outer(-P[:, 0] * R, right) + np.outer(P[:, 1] * R, upf)
    if npz_dir is None:
        return {"materials": mats}
    f = Path(npz_dir) / f"spare{tag}.npz"
    np.savez(f, P=W, F=np.vstack(Fs), UV=np.vstack(UVs), M=np.concatenate(Ms))
    return {"npz": str(f), "materials": mats}
