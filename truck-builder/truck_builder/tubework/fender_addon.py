"""The tube fenders as a truck-builder add-on (owner 11-15, the Espolon): one mesh, its own socket, needing the rock
sliders it stands on. Wired like fullrack: build.py writes the parts to an npz before the Blender stage,
chassis_blender exports them with export_addon (unique frame and bone names: no .001), and addons() writes the
class and socket into the pack.

Recipe: "tube_fenders": {"fit": "fits/espolon.json", "name", "desc", "price", "mass"}
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

FRAME, BONE = "tubefenders_01", "BoneTubeFenders_cdt"


def _camel(name: str) -> str:
    from ..gear import camel
    return camel(name)


ROOT = Path(__file__).resolve().parents[2]


def _rel(p) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def option(r) -> dict:
    """the fender design: the order's tube_flares piece (Tubeworks, recipe "tube_fenders": {"order": ...}), or the
    built-in owner lines for a recipe that has no order yet"""
    from .pieces import fenders as fd
    if r.tube_fenders.get("order"):
        from . import order
        o = order.load(_rel(r.tube_fenders["order"]))
        p = order.piece(o, "tube_flares")
        if p is None:
            raise SystemExit(f"tube fenders: the order {r.tube_fenders['order']} has no tube_flares piece")
        return {"kind": "lines", **p, "r": order.style(o)["main_r"]}
    return fd.OWNER


def build_parts(r):
    """[(cell, V, F)] for the recipe's fenders, from its survey and its design"""
    from .pieces import fenders as fd, fender_lines as fl
    d = np.load(_rel(r.tube_fenders["fit"]).with_suffix(".npz"))
    from . import frame
    opt = option(r)
    g = frame.Graph()
    parts = fl.build(opt, fd.Skin(d["skin_P"]), d["rockers_P"], r=opt.get("r", 0.019),
                     surface=fl.Surface(d["skin_P"], d["skin_F"]), graph=g)
    try:
        frame.check_free_ends(g)                   # a tube that lands on nothing fails the build (spec section 3)
    except ValueError as e:
        raise SystemExit(f"tube fenders: {e}")
    return parts, opt


def write_parts(r, out: Path) -> Path:
    """the fender meshes (export space, both sides), from the survey of the installed truck"""
    from .pieces import fenders as fd
    parts, opt = build_parts(r)
    V, F, C, base = [], [], [], 0
    for cell, v, f in parts:
        V.append(np.asarray(v, float))
        for q in f:
            F.append([int(i) + base for i in q]); C.append("steel")
        base += len(v)
    tris = [(q[0], q[i], q[i + 1]) for q in F for i in range(1, len(q) - 1)]
    if len(tris) > 65534:
        raise SystemExit(f"tube fenders: {len(tris)} triangles, the converter caps a mesh at 65,534")
    # each fender's side outline (export x, z = engine x, y): the rail's centre line closed down past the body's
    # bottom. chassis_blender lines the body inside it in black (liner.py, owner 11-16).
    polys = {}
    for key, ln in opt["lines"].items():
        xy, _u, _n = fd.rail_path(ln["pts"], opt.get("corner", 0.05), n=320)
        polys[f"poly_{key}"] = np.vstack([[xy[0, 0], 0.30], xy, [xy[-1, 0], 0.30]])
    np.savez_compressed(out, V=np.vstack(V), F=np.array(tris, np.int32), **polys)
    return out


def _cls(r, mesh, frame, bone, ui, desc, price, mass, sock, need=""):
    return f"""<TruckAddon>
	<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tuning/{mesh}" MeshFrame="{frame}">
		<Body ImpactType="Truck" Mass="{mass}" ModelFrame="{bone}">
			<Constraint Type="Rigid" />
		</Body>
	</PhysicsModel>
	<GameData
		CameraPreset="side_l"
		Category="miscellenious"
		IsCustomizable="false"
		Price="{price}"
		UnlockByExploration="false"
		UnlockByRank="1"
	>
		<UiDesc UiDesc="{desc}" UiIcon30x30="" UiIcon40x40="" UiName="{ui}" />
{need}		<InstallSocket Type="{sock}" />
	</GameData>
</TruckAddon>
"""


def addons(r) -> tuple[str, dict[str, bytes]]:
    """(sockets block, files): ONE fender socket with two choices (owner 11-15: "we want to retain the option for
    the current rubber flares"): the stock black flares, lifted out of the body as their own piece (export_cc0
    "flares"), fitted by default, and the tube fenders in their place. The tube fenders stand on the rock sliders,
    so they need them. Laid out as gear.rockers ("miscellenious" is the game's own spelling) and gear.bumpers
    (a default piece in the socket)."""
    K = r.tube_fenders
    S = K.get("stock", {})
    sock = f"{_camel(r.name)}Fenders"
    need = f'\t\t<RequiredAddon Types="{r.name}_rocker" />\n' if r.rocker and r.rocker.get("addon") else ""
    tube = _cls(r, f"{r.name}_tubefenders", FRAME, BONE, K.get("name", "Tube Fenders"), K.get("desc", ""),
                K.get("price", 1200), K.get("mass", 40), sock, need)
    stock = _cls(r, f"{r.name}_flares", "flares_01", "BoneFlares_cdt", S.get("name", "Stock Flares"),
                 S.get("desc", "The black bolt-on flares."), S.get("price", 0), S.get("mass", 15), sock)
    # DefaultAddon alone fits the flares only to a truck bought after they existed; RequiredAddonIfNoConflicts fits
    # them to every truck, the owner's saved Espolon too (build_alpine_truck.py, owner 11-03; stock traun_br0d)
    block = (f'\t\t<AddonSockets DefaultAddon="{r.name}_flares" RequiredAddonIfNoConflicts="{r.name}_flares">\n\t\t\t<Socket Names="{sock}" Offset="(0; 0; 0)" '
             f'ParentFrame="ChassisBone_cdt" />\n\t\t</AddonSockets>\n')
    return block, {f"classes/trucks/{r.name}_tuning/{r.name}_tubefenders.xml": tube.encode("utf-8"),
                   f"prebuild/meshes/trucks_tuning_{r.name}_tubefenders": r.tube_fenders_mesh.read_bytes(),
                   f"classes/trucks/{r.name}_tuning/{r.name}_flares.xml": stock.encode("utf-8"),
                   f"prebuild/meshes/trucks_tuning_{r.name}_flares": r.piece_meshes["flares"].read_bytes()}
