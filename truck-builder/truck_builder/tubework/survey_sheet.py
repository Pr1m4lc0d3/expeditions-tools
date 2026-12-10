"""The survey's review sheet: the truck as measured, its body lines, wheel openings and tyre envelope.

    python -m truck_builder.tubework.survey_sheet fits/espolon.json "<out folder>"

Grey/white = the truck as installed; black = the current flares; red = the biggest tyre at full
compression; yellow = the body's shoulder line (fender crown into the fin); blue = each opening's lip.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from .. import paths
from . import landmarks as L

paths.setup()
from saber import gamepaths  # noqa: E402

COLOURS = {"skin": [0.92, 0.92, 0.90, 1], "glass": [0.3, 0.4, 0.45, 1], "hardtop": [0.85, 0.85, 0.83, 1],
           "cage": [0.08, 0.08, 0.09, 1], "fullrack": [0.08, 0.08, 0.09, 1], "front_bumper": [0.25, 0.25, 0.27, 1],
           "rear_bumper": [0.25, 0.25, 0.27, 1], "carrier": [0.25, 0.25, 0.27, 1], "rockers": [0.20, 0.20, 0.22, 1],
           "flares": [0.03, 0.03, 0.035, 1], "flare_bolts": [0.5, 0.5, 0.5, 1], "wheeltubs": [0.15, 0.15, 0.15, 1]}

# eye, target, lens: engine axes. game camera = behind-left and above, as the garage shows the truck
VIEWS = {"1_side": ([0.0, 1.0, 7.5], [0.0, 0.95, 0.0], 32),
         "2_front_three_quarter": ([4.6, 1.8, 3.6], [0.3, 0.9, 0.0], 35),
         "3_game_camera": ([-4.8, 2.6, 3.9], [0.0, 0.9, 0.0], 32),
         "4_front_wheel": ([2.4, 1.3, 4.2], [1.45, 0.80, 0.85], 40),
         "5_rear_wheel": ([-0.4, 1.3, 4.2], [-1.25, 0.80, 0.85], 40),
         "6_top": ([0.0, 8.0, 0.01], [0.0, 0.8, 0.0], 30)}


def build(cfg_path: Path, out_dir: Path) -> Path:
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    d = np.load(cfg_path.with_suffix(".npz"))
    wh = cfg["wheels"]
    sl = L.side_lines(d["skin_P"], band=0.04)
    shoulder = sl["belt"]
    lines = []
    for s in (1, -1):
        lines.append({"pts": (shoulder * [1, 1, s] + [0, 0.004 * s * 0, 0.01 * s]).tolist(), "rgb": [1.0, 0.8, 0.0], "r": 0.009})
    for hx in (wh["hub_f_x"], wh["hub_r_x"]):
        o = L.opening(d["flares_P"], hx, wh["hub_y"])
        for s in (1, -1):
            lines.append({"pts": (o[:, 2:5] * [1, 1, s] + [0, 0, 0.01 * s]).tolist(), "rgb": [0.1, 0.45, 1.0], "r": 0.008})
    tyres = [{"hub": [hx, wh["hub_y"] + wh["up"]], "r": wh["radius"], "z": wh["centre_z"], "half_w": wh["half_width"]}
             for hx in (wh["hub_f_x"], wh["hub_r_x"])]
    out_dir.mkdir(parents=True, exist_ok=True)
    spec = {"npz": str(cfg_path.with_suffix(".npz")), "out_dir": str(out_dir), "parts": COLOURS, "tyres": tyres,
            "lines": lines, "views": VIEWS, "res": [1400, 900]}
    with tempfile.TemporaryDirectory() as tmp:
        sp = Path(tmp) / "spec.json"; sp.write_text(json.dumps(spec), encoding="utf-8")
        r = subprocess.run([str(gamepaths.blender()), "-b", "--factory-startup", "-P",
                            str(Path(__file__).with_name("render_blender.py")), "--", str(sp)],
                           capture_output=True, text=True, timeout=1800)
    if r.returncode or "RENDER OK" not in r.stdout:
        print(r.stdout[-4000:], r.stderr[-3000:])
        raise SystemExit("render failed")
    return sheet(out_dir, cfg)


def sheet(out_dir: Path, cfg: dict) -> Path:
    from PIL import Image, ImageDraw
    names = list(VIEWS)
    shots = [Image.open(out_dir / f"{n}.png").convert("RGB").resize((933, 600)) for n in names]
    W, H = shots[0].size
    img = Image.new("RGB", (W * 3, H * 2 + 70), (238, 238, 234))
    for i, s in enumerate(shots):
        img.paste(s, ((i % 3) * W, 70 + (i // 3) * H))
    dr = ImageDraw.Draw(img)
    wh = cfg["wheels"]
    dr.text((14, 10), f"Survey: {cfg['truck_mesh']} as installed. Black = today's flares. Red = {wh['radius'] * 2 / 0.0254:.0f} in tyre "
                      f"raised {wh['up'] * 100:.1f} cm (full compression).", fill=(0, 0, 0))
    dr.text((14, 34), "Yellow = the body's shoulder line (fender crown into the fin). Blue = each opening's lip, "
                      "today's flare edge.", fill=(0, 0, 0))
    out = out_dir / "survey_sheet.png"
    img.save(out)
    return out


if __name__ == "__main__":
    print(build(Path(sys.argv[1]).resolve(), Path(sys.argv[2])))
