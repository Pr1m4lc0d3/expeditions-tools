"""Review sheet for the Espolon's flat fenders (owner 11-15): the re-cut body (flat_wells.py -> export_cc0.py) in
its own baked texture, the flat tube fenders on the new openings, the surveyed rack, cage and rockers, and the
42 in tyre at full compression.

    python -m truck_builder.tubework.flat_review fits/espolon.json <body.glb> <albedo.png> <openings.json> <out dir>
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from .. import paths
from . import check
from .pieces import fenders as fd

paths.setup()
from saber import gamepaths  # noqa: E402

DY = 0.433
EXTRA = ("fullrack", "cage", "rockers")


def to_blender(P):
    P = np.asarray(P, float)
    return np.c_[P[:, 2], -P[:, 0], P[:, 1] - DY]


def tri(F):
    return np.array([(f[0], f[i], f[i + 1]) for f in F for i in range(1, len(f) - 1)], np.int32)


VIEWS_ENGINE = {"1_side": ([0.0, 1.0, 7.0], [0.0, 0.95, 0.0], 32),
                "2_game": ([-4.6, 2.4, 4.4], [0.0, 0.9, 0.0], 30),
                "3_front34": ([4.6, 1.5, 3.4], [0.8, 0.9, 0.4], 30),
                "4_front_close": ([2.4, 1.25, 2.9], [1.40, 0.95, 0.85], 40),
                "5_rear_close": ([-0.4, 1.25, 2.9], [-1.25, 0.95, 0.85], 40),
                "6_rear34": ([-4.8, 1.4, -3.4], [-0.6, 0.9, -0.4], 30),
                "7_nose": ([3.6, 1.45, 1.9], [1.95, 1.05, 0.55], 45),
                "8_nose_top": ([2.9, 2.4, 1.3], [1.95, 1.05, 0.6], 45),
                # the seam where each flare meets the body (owner 11-16: "fit seamlessly against the side")
                "9_rear_top": ([-1.0, 2.3, 1.75], [-1.2, 1.1, 0.88], 40),
                "10_rear_along": ([-3.0, 1.35, 1.25], [-1.1, 1.05, 0.86], 45),
                "11_front_top": ([1.4, 2.3, 1.75], [1.3, 1.15, 0.86], 40),
                "12_rear_under": ([-1.15, 0.55, 2.2], [-1.2, 1.0, 0.85], 40),
                "13_rear_corner_hi": ([-1.25, 1.55, 1.25], [-1.42, 1.15, 0.84], 60),
                "14_rear_corner_lo": ([-0.75, 1.5, 1.25], [-0.90, 1.15, 0.84], 60),
                # the owner's in-game shot 11-16 20:02: low, ahead of the rear wheel, looking back along the side
                "15_owner_rear_low": ([0.35, 0.95, 2.05], [-1.05, 0.95, 0.85], 24),
                "16_rear_side_flat": ([-1.2, 0.95, 4.0], [-1.2, 0.95, 0.85], 35)}


def main(cfg_path, glb, albedo, openings, out_dir):
    cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
    wh = cfg["wheels"]
    d = np.load(Path(cfg_path).with_suffix(".npz"))
    op = json.loads(Path(openings).read_text(encoding="utf-8"))["engine"]
    opt = fd.OWNER if "source" in json.loads(Path(openings).read_text(encoding="utf-8")) else {"kind": "flat", "openings": op, "reach": 0.15, "corner": 0.08}
    exported = opt.get("kind") == "lines"
    if exported:                                   # the no-gaps build: meshes in export space, wound outward
        from .pieces import fender_lines as fl
        parts = fl.build(opt, fd.Skin(d["skin_P"]), d["rockers_P"], surface=fl.Surface(d["skin_P"], d["skin_F"]))
    else:
        parts = fd.build(opt, fd.Skin(d["skin_P"]))
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    arrays, labels = {}, []
    for cell in ("steel", "sheet"):
        P, F, base = [], [], 0
        for c, v, f in parts:
            if c == cell:
                P.append(v); F += [tuple(int(i) + base for i in q) for q in f]; base += len(v)
        P = np.vstack(P)
        if exported:                               # export (x fwd, y left, z up) -> Blender: a rotation, winding kept
            arrays[f"fender_{cell}_P"] = np.c_[P[:, 1], -P[:, 0], P[:, 2] - DY]; arrays[f"fender_{cell}_F"] = tri(F)
        else:
            arrays[f"fender_{cell}_P"] = to_blender(P); arrays[f"fender_{cell}_F"] = tri(F)[:, ::-1]
        labels.append(f"fender_{cell}")
    if exported:
        parts = [(c, fl.X2E(v), f) for c, v, f in parts]          # engine axes again for the clearance check
    for k in EXTRA:
        arrays[f"{k}_P"] = to_blender(d[f"{k}_P"]); arrays[f"{k}_F"] = d[f"{k}_F"][:, ::-1]; labels.append(k)
    npz = out_dir / "extra.npz"
    np.savez_compressed(npz, labels=np.array(labels), **arrays)
    V = np.vstack([v for _c, v, _f in parts])
    gaps = {ax: round(check.tyre_gap(V[np.abs(V[:, 0] - hx) < 1.0], hx, wh["hub_y"], wh["radius"], wh["half_width"],
                                     wh["centre_z"], wh["up"], st)[0] * 100, 1)
            for ax, hx, st in (("front", wh["hub_f_x"], wh["steer_deg"]), ("rear", wh["hub_r_x"], 0.0))}
    tyres = [{"x": s * wh["centre_z"], "y": -hx, "z": wh["hub_y"] + wh["up"] - DY, "r": wh["radius"], "half_w": wh["half_width"]}
             for hx in (wh["hub_f_x"], wh["hub_r_x"]) for s in (1, -1)]
    views = {n: (to_blender([e])[0].tolist(), to_blender([t])[0].tolist(), lens) for n, (e, t, lens) in VIEWS_ENGINE.items()}
    spec = {"glb": str(glb), "albedo": str(albedo), "hide": ["fstock", "rstock", "flares"], "extra": str(npz),
            "colours": {"fender_steel": [0.03, 0.03, 0.035, 1], "fender_sheet": [0.05, 0.05, 0.055, 1],
                        "fullrack": [0.05, 0.05, 0.06, 1], "cage": [0.05, 0.05, 0.06, 1], "rockers": [0.12, 0.12, 0.13, 1]},
            "tyres": tyres, "views": views, "out_dir": str(out_dir), "res": [1400, 900]}
    if exported:                                   # the black liner the tube fenders add-on carries (liner.py, owner 11-16)
        spec["liner_polys"] = [np.vstack([[xy[0, 0], 0.30], xy, [xy[-1, 0], 0.30]]).tolist()
                               for xy in (fd.rail_path(ln["pts"], opt.get("corner", 0.05), n=320)[0] for ln in opt["lines"].values())]
        spec["liner_path"] = str(Path(__file__).resolve().parents[1]); spec["dy"] = DY
    with tempfile.TemporaryDirectory() as tmp:
        sp = Path(tmp) / "spec.json"; sp.write_text(json.dumps(spec), encoding="utf-8")
        r = subprocess.run([str(gamepaths.blender()), "-b", "--factory-startup", "-P",
                            str(Path(__file__).with_name("review_glb_blender.py")), "--", str(sp)],
                           capture_output=True, text=True, timeout=1800)
    npz.unlink()
    if r.returncode or "RENDER OK" not in r.stdout:
        print(r.stdout[-4000:], r.stderr[-3000:])
        raise SystemExit("render failed")
    from PIL import Image, ImageDraw
    names = list(VIEWS_ENGINE)
    W, H = 933, 600
    img = Image.new("RGB", (W * 3, H * 2 + 60), (238, 238, 234))
    for i, n in enumerate(names):
        img.paste(Image.open(out_dir / f"{n}.png").convert("RGB").resize((W, H)), ((i % 3) * W, 60 + (i // 3) * H))
    ImageDraw.Draw(img).text((14, 12), f"Espolon flat fenders: body re-cut to the fender lines, two-rail tube fenders with the flat sheet. "
                             f"{wh['radius'] * 2 / 0.0254:.0f} in tyre at full compression (red): clearance front "
                             f"{gaps['front']:+.1f} cm, rear {gaps['rear']:+.1f} cm.", fill=(0, 0, 0))
    out = out_dir / "flat_fenders_sheet.png"
    img.save(out)
    print(out)


if __name__ == "__main__":
    main(*sys.argv[1:6])
