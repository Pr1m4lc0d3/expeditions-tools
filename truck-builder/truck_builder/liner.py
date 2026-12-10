"""The tube fenders' black liner (owner 11-16: "the portion of the body that shows inside of the fender flare area
should be made black to match the flare color, so as to make it look like it is part of the flare metal").

The body's own skin inside each fender's line, lifted 1.5 mm off the paint, in the fenders' steel. It rides in the
tube fenders add-on, so the body under the stock flares keeps its paint (the body's texture is shared by both
choices: painting it black showed in ragged patches round the stock flares).

Pure numpy (chassis_blender runs it inside Blender). Export space: x forward, y left, z up; a fender's side outline
is (x, z), closed down past the body's bottom.
"""
from __future__ import annotations

import numpy as np

LIFT = 0.0015          # off the paint: enough not to flicker against it, too little to see as a step


def inside(pts: np.ndarray, poly: np.ndarray) -> np.ndarray:
    """even-odd test of each (x, z) point against a closed polygon"""
    x, z = pts[:, 0], pts[:, 1]
    hit = np.zeros(len(pts), bool)
    for (x1, z1), (x2, z2) in zip(poly, np.roll(poly, -1, axis=0)):
        cross = (z1 > z) != (z2 > z)
        with np.errstate(divide="ignore", invalid="ignore"):
            xc = (x2 - x1) * (z - z1) / (z2 - z1) + x1
        hit ^= cross & (x < xc)
    return hit


def faces(centres: np.ndarray, normals: np.ndarray, polys, side_min=0.70, facing=0.3) -> np.ndarray:
    """which faces are outer skin inside a fender: out past side_min, facing outward, inside an outline"""
    side = np.abs(centres[:, 1]) > side_min
    out = normals[:, 1] * np.sign(centres[:, 1]) > facing
    keep = side & out
    within = np.zeros(len(centres), bool)
    for poly in polys:
        within |= inside(centres[:, [0, 2]], np.asarray(poly, float))
    return keep & within
