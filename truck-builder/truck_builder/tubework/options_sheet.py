"""Line options for a piece, rendered on the surveyed truck, one column per option (spec: "Choices, then detail").

    python -m truck_builder.tubework.options_sheet fits/espolon.json "<out folder>"

Plain tubes and the flat sheet only: no welds, plates or lamps yet. The truck's current flares are left off;
the 42 in tyre at full compression is shown in red.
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

SHOW = ("skin", "glass", "hardtop", "cage", "fullrack", "front_bumper", "rear_bumper", "carrier", "rockers")
COLOURS = {"skin": [0.92, 0.92, 0.90, 1], "glass": [0.3, 0.4, 0.45, 1], "hardtop": [0.85, 0.85, 0.83, 1],
           "cage": [0.08, 0.08, 0.09, 1], "fullrack": [0.08, 0.08, 0.09, 1], "front_bumper": [0.25, 0.25, 0.27, 1],
           "rear_bumper": [0.25, 0.25, 0.27, 1], "carrier": [0.25, 0.25, 0.27, 1], "rockers": [0.20, 0.20, 0.22, 1],
           "fender_steel": [0.03, 0.03, 0.035, 1], "fender_sheet": [0.06, 0.06, 0.07, 1]}
VIEWS = {"side": ([0.0, 0.95, 7.2], [0.0, 0.95, 0.0], 32),
         "game": ([-4.6, 2.4, 4.4], [0.0, 0.9, 0.0], 30),
         "front34": ([4.8, 1.4, 3.6], [0.6, 0.9, 0.3], 32),
         "top": ([0.0, 6.5, 2.2], [0.0, 0.9, 0.6], 30)}


def build(cfg_path: Path, out_dir: Path) -> Path:
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    wh = cfg["wheels"]
    d = np.load(cfg_path.with_suffix(".npz"))
    skin = fd.Skin(d["skin_P"])
    out_dir.mkdir(parents=True, exist_ok=True)
    notes = {}
    for name, opt in fd.OPTIONS.items():
        parts = fd.build(opt, skin)
        arrays = {f"{k}_{s}": d[f"{k}_{s}"] for k in SHOW for s in "PF"}
        arrays["skin_F"] = cut_openings(d["skin_P"], d["skin_F"], opt)
        for cell in ("steel", "sheet"):
            P, F, base = [], [], 0
            for c, v, f in parts:
                if c != cell:
                    continue
                P.append(v); F += [tuple(int(i) + base for i in q) for q in f]; base += len(v)
            arrays[f"fender_{cell}_P"] = np.vstack(P)
            arrays[f"fender_{cell}_F"] = _faces(F)
        npz = out_dir / f"{name}.npz"
        np.savez_compressed(npz, **arrays)
        V = np.vstack([v for _c, v, _f in parts])
        gaps = {}
        for ax, hx, st in (("front", wh["hub_f_x"], wh["steer_deg"]), ("rear", wh["hub_r_x"], 0.0)):
            gaps[ax] = round(check.tyre_gap(V[np.abs(V[:, 0] - hx) < 1.0], hx, wh["hub_y"], wh["radius"], wh["half_width"],
                                            wh["centre_z"], wh["up"], st)[0] * 100, 1)
        notes[name] = gaps
        tyres = [{"hub": [hx, wh["hub_y"] + wh["up"]], "r": wh["radius"], "z": wh["centre_z"], "half_w": wh["half_width"],
                  "rgba": [0.9, 0.15, 0.1, 0.22]} for hx in (wh["hub_f_x"], wh["hub_r_x"])]
        spec = {"npz": str(npz), "out_dir": str(out_dir / name), "parts": COLOURS, "tyres": tyres, "views": VIEWS,
                "res": [1200, 800]}
        with tempfile.TemporaryDirectory() as tmp:
            sp = Path(tmp) / "spec.json"; sp.write_text(json.dumps(spec), encoding="utf-8")
            r = subprocess.run([str(gamepaths.blender()), "-b", "--factory-startup", "-P",
                                str(Path(__file__).with_name("render_blender.py")), "--", str(sp)],
                               capture_output=True, text=True, timeout=1800)
        if r.returncode or "RENDER OK" not in r.stdout:
            print(r.stdout[-4000:], r.stderr[-3000:])
            raise SystemExit(f"render failed: {name}")
        npz.unlink()
    return sheet(out_dir, notes)


def cut_openings(P, F, opt, side_z=0.55):
    """the body with its old fender skin cut away under each new fender's line (side view, outer sides
    only), as the real install would trim it; for the review renders"""
    from matplotlib.path import Path as MPath
    c = P[F].mean(axis=1)
    keep = np.ones(len(F), bool)
    for key in ("front", "rear"):
        xy, _u = fd.profile(opt[key])
        poly = MPath(np.vstack([xy, xy[:1]]))
        inside = poly.contains_points(c[:, :2]) & (np.abs(c[:, 2]) > side_z)
        keep &= ~inside
    return F[keep]


def _faces(F):
    """any polygons (quads, tube end caps) as one triangle array: fan-split, winding kept"""
    return np.array([(f[0], f[i], f[i + 1]) for f in F for i in range(1, len(f) - 1)], np.int32)


def sheet(out_dir: Path, notes: dict) -> Path:
    from PIL import Image, ImageDraw
    names = list(notes)
    W, H = 840, 560
    img = Image.new("RGB", (W * len(names), H * len(VIEWS) + 90), (238, 238, 234))
    dr = ImageDraw.Draw(img)
    dr.text((14, 10), "Espolon tube fender line options: plain tubes + the flat sheet only (no welds, plates, lamps yet). "
                      "Today's flares are off. Red = 42 in tyre at full compression.", fill=(0, 0, 0))
    for c, n in enumerate(names):
        g = notes[n]
        dr.text((c * W + 14, 40), f"{n.replace('_', ' ', 1).replace('_', ' ')}   tyre clearance at 42 in, full lock + "
                                  f"compression: front {g['front']:+.1f} cm, rear {g['rear']:+.1f} cm", fill=(0, 0, 0))
        for r, v in enumerate(VIEWS):
            im = Image.open(out_dir / n / f"{v}.png").convert("RGB").resize((W - 6, H - 6))
            img.paste(im, (c * W + 3, 90 + r * H))
    out = out_dir / "fender_options.png"
    img.save(out)
    return out


if __name__ == "__main__":
    print(build(Path(sys.argv[1]).resolve(), Path(sys.argv[2])))
