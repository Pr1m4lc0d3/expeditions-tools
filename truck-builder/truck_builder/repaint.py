"""Clean paint on a baked body.

    python -m truck_builder.repaint <baked.glb> <colour.png> <normal.png> <panels.json> <out colour> <out normal>

The source model's colour carries its seams and blotches. Inside each fitted panel the paint is laid
fresh in one colour and the normal map goes flat, since the mesh there is now the true surface.
Anything bright or red inside a panel's keep boxes (an emblem, a handle) stays as it was. Panels are inset from their
edges so real shut lines, which sit outside them, survive.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from . import paths

paths.setup()
from saber import gamepaths  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
DUMP = '''
import bpy, json, sys
import numpy as np
a = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=a[0])
o = bpy.data.objects["body"]
me = o.data
me.calc_loop_triangles()
n = len(me.loop_triangles)
tri = np.empty(n * 3, np.int64); me.loop_triangles.foreach_get("vertices", tri)
lo = np.empty(n * 3, np.int64); me.loop_triangles.foreach_get("loops", lo)
co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
M = np.array(o.matrix_world); co = co @ M[:3, :3].T + M[:3, 3]
uv = np.empty(len(me.loops) * 2); me.uv_layers[0].data.foreach_get("uv", uv)
np.savez(a[1], tri=tri.reshape(-1, 3), lo=lo.reshape(-1, 3), co=co, uv=uv.reshape(-1, 2))
'''


def geometry(glb: Path) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        script, out = Path(tmp) / "dump.py", Path(tmp) / "g.npz"
        script.write_text(DUMP, encoding="utf-8")
        subprocess.run([str(gamepaths.blender()), "-b", "--factory-startup", "-P", str(script), "--", str(glb), str(out)],
                       capture_output=True, text=True, timeout=300, check=True)
        return dict(np.load(out))


def position_map(g: dict, size: int, scale: float) -> tuple[np.ndarray, np.ndarray]:
    """each texel's place on the car (fwd, left, up, metres) and its face normal; nan where no face"""
    tri, lo = g["tri"], g["lo"]
    p = np.stack([-g["co"][:, 1], g["co"][:, 0], g["co"][:, 2]], 1) * scale
    uv = g["uv"] * size
    uv[:, 1] = size - uv[:, 1]
    pos = np.full((size, size, 3), np.nan, np.float32)
    nrm = np.zeros((size, size, 3), np.float32)
    for t, l in zip(tri, lo):
        a, b, c = uv[l[0]], uv[l[1]], uv[l[2]]
        x0, x1 = int(min(a[0], b[0], c[0])) - 1, int(max(a[0], b[0], c[0])) + 2
        y0, y1 = int(min(a[1], b[1], c[1])) - 1, int(max(a[1], b[1], c[1])) + 2
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, size), min(y1, size)
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-9 or x1 <= x0 or y1 <= y0:
            continue
        X, Y = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        w0 = ((b[1] - c[1]) * (X - c[0]) + (c[0] - b[0]) * (Y - c[1])) / d
        w1 = ((c[1] - a[1]) * (X - c[0]) + (a[0] - c[0]) * (Y - c[1])) / d
        w2 = 1 - w0 - w1
        m = (w0 > -0.05) & (w1 > -0.05) & (w2 > -0.05)
        if not m.any():
            continue
        q = w0[m, None] * p[t[0]] + w1[m, None] * p[t[1]] + w2[m, None] * p[t[2]]
        yy, xx = Y[m].astype(int), X[m].astype(int)
        pos[yy, xx] = q
        n = np.cross(p[t[1]] - p[t[0]], p[t[2]] - p[t[0]])
        nrm[yy, xx] = n / max(np.linalg.norm(n), 1e-12)
    return pos, nrm


def panel_mask(P: dict, pos: np.ndarray, nrm: np.ndarray, inset: float) -> np.ndarray:
    f, l, u = pos[..., 0], pos[..., 1], pos[..., 2]
    top = P["axis"] == "top"
    v = l if top else u
    f0, f1, a0, a1 = P["box"]
    with np.errstate(invalid="ignore"):
        m = (f > f0 + inset) & (f < f1 - inset) & (v > a0 + inset) & (v < a1 - inset)
        m &= (nrm[..., 2] if top else np.abs(nrm[..., 1])) > 0.3
        if P.get("side"):
            m &= np.sign(l) == P["side"]
        if P.get("up_min") is not None:
            m &= u > P["up_min"]
        for b in P.get("out", []):
            m &= ~((f > b[0]) & (f < b[1]) & (v > b[2]) & (v < b[3]))
    return m


def repaint(glb: Path, colour: Path, normal: Path, panels: list, scale: float, out_colour: Path, out_normal: Path, inset: float = 0.03) -> None:
    c = np.array(Image.open(colour).convert("RGB"))
    n = np.array(Image.open(normal).convert("RGB"))
    pos, nrm = position_map(geometry(glb), c.shape[0], scale)
    r, g, b = (c[..., i].astype(int) for i in range(3))
    bright = (c.max(2) > 125) | (r > b * 1.3 + 12)        # emblems and badges, where a panel says to look
    mask, keep = np.zeros(c.shape[:2], bool), np.zeros(c.shape[:2], bool)
    for P in panels:
        mask |= panel_mask(P, pos, nrm, inset)
        for box in P.get("keep", []):
            keep |= panel_mask({**P, "box": box, "out": []}, pos, nrm, 0.0) & bright
    # keep-outs (a scoop) keep their shading but not an old paint shade beside the new one
    shape = np.zeros_like(mask)
    for P in panels:
        for box in P.get("out", []):
            shape |= panel_mask({**P, "box": box, "out": []}, pos, nrm, 0.0)
    fix = (mask & ~keep) | (shape & (b > r * 1.15) & (c.max(2) > 38) & (c.max(2) < 110))
    tone = np.median(c[fix & (b > r)], axis=0).astype(np.uint8)
    print("paint", tone, "panel texels", int(mask.sum()), "kept", int(keep.sum()))
    c[fix] = tone
    n[fix] = (128, 128, 255)
    Image.fromarray(c).save(out_colour)
    Image.fromarray(n).save(out_normal)


def main() -> int:
    if len(sys.argv) != 8:
        print(__doc__)
        return 2
    a = sys.argv[1:]
    repaint(Path(a[0]), Path(a[1]), Path(a[2]), json.loads(Path(a[3]).read_text(encoding="utf-8")), float(a[4]), Path(a[5]), Path(a[6]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
