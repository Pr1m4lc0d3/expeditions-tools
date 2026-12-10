"""The grid side view (spec "The grid side view", owner 11-15): the truck from its left side with no perspective, a
grid in truck metres every 10 cm (labelled every 50 cm), and the largest tyre drawn at full travel. The owner draws
his line on it; Claude reads the points off the grid lines, never by eye, and says them back before building.

    python -m truck_builder.tubework.grid_view orders/espolon.json <body.glb> <albedo.png> <out.png> [--lines]

--lines draws the order's current rail lines in blue (to mark up a change to an existing piece).
Engine axes: x forward, y up. The picture's left is the truck's front (camera on the left side, +z).
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .. import paths
from . import order as order_mod
from .flat_review import DY, to_blender

paths.setup()
from saber import gamepaths  # noqa: E402

X0, X1, Y0, Y1 = -2.6, 2.7, 0.25, 2.25          # the window, truck metres
W = 2800


def px(x, y, H):
    """truck (x, y) -> picture pixel; the front is on the left"""
    s = W / (X1 - X0)
    return (X1 - x) * s, (Y1 - y) * s


def main(order_path, glb, albedo, out, lines=False) -> Path:
    o = order_mod.load(Path(order_path))
    root = Path(__file__).resolve().parents[2]
    cfg = json.loads((root / o["fit"]).read_text(encoding="utf-8"))
    wh = cfg["wheels"]
    H = int(round(W * (Y1 - Y0) / (X1 - X0)))
    cx, cy = (X0 + X1) / 2, (Y0 + Y1) / 2
    tyres = [{"x": wh["centre_z"], "y": -hx, "z": wh["hub_y"] + wh["up"] - DY, "r": wh["radius"], "half_w": wh["half_width"]}
             for hx in (wh["hub_f_x"], wh["hub_r_x"])]
    with tempfile.TemporaryDirectory() as tmp:
        extra = Path(tmp) / "extra.npz"
        np.savez(extra, labels=np.array([], dtype=str))
        spec = {"glb": str(glb), "albedo": str(albedo), "hide": ["Cube", "heal", "flares"], "extra": str(extra), "colours": {},
                "tyres": tyres, "ortho": X1 - X0, "out_dir": tmp, "res": [W, H],
                "views": {"grid": (to_blender([(cx, cy, 20.0)])[0].tolist(), to_blender([(cx, cy, 0.0)])[0].tolist(), 50)}}
        sp = Path(tmp) / "spec.json"; sp.write_text(json.dumps(spec), encoding="utf-8")
        r = subprocess.run([str(gamepaths.blender()), "-b", "--factory-startup", "-P",
                            str(Path(__file__).with_name("review_glb_blender.py")), "--", str(sp)],
                           capture_output=True, text=True, timeout=1800)
        if "RENDER OK" not in r.stdout:
            print(r.stdout[-3000:], r.stderr[-2000:])
            raise SystemExit("grid view: render failed")
        img = Image.open(Path(tmp) / "grid.png").convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")
    try:
        font = ImageFont.truetype("arial.ttf", 22)
    except OSError:
        font = ImageFont.load_default()
    for k in range(int(np.floor(X0 * 10)), int(np.ceil(X1 * 10)) + 1):
        x = k / 10; u, _ = px(x, 0, H); major = k % 5 == 0
        d.line([(u, 0), (u, H)], fill=(0, 90, 200, 150 if major else 55), width=2 if major else 1)
        if major:
            d.text((u + 3, H - 28), f"x {x:+.1f}", fill=(0, 60, 160), font=font)
    for k in range(int(np.floor(Y0 * 10)), int(np.ceil(Y1 * 10)) + 1):
        y = k / 10; _, v = px(0, y, H); major = k % 5 == 0
        d.line([(0, v), (W, v)], fill=(0, 90, 200, 150 if major else 55), width=2 if major else 1)
        if major:
            d.text((4, v + 2), f"y {y:.1f}", fill=(0, 60, 160), font=font)
    if lines:                                      # the order's current rail centre lines
        from .pieces import fenders as fd
        for p in o["pieces"]:
            for ln in p.get("lines", {}).values():
                xy, _u, _n = fd.rail_path(ln["pts"], p.get("corner", 0.05), n=200)
                d.line([px(x, y, H) for x, y in xy], fill=(30, 110, 255, 230), width=4)
                for x, y in ln["pts"]:
                    u, v = px(x, y, H); d.ellipse([u - 7, v - 7, u + 7, v + 7], outline=(30, 110, 255), width=3)
    d.text((14, 12), f"{o['truck']}: left side, no perspective. Grid every 10 cm, labels every 50 cm (truck metres). "
           f"Front is on the LEFT. Red: the {wh['radius'] * 2 / 0.0254:.0f} in tyre at full travel. Draw your line on it.",
           fill=(0, 0, 0), font=font)
    out = Path(out); out.parent.mkdir(parents=True, exist_ok=True); img.save(out)
    print(out)
    return out


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    main(*a[:4], lines="--lines" in sys.argv)
