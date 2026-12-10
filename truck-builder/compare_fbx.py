#!/usr/bin/env python3
"""Compare the geometry of two exported truck FBX files, vertex by vertex.

    python compare_fbx.py <baseline.fbx> <new.fbx>

Stricter than compare_pak.py on a mesh: the converter's output changes from run to run, so only
the FBX shows whether a code change moved a single vertex. Exit code 1 on any difference.
"""

from __future__ import annotations

import sys

import numpy as np

from truck_builder import paths

paths.setup()
from saber import fbx_read  # noqa: E402

TOLERANCE = 2e-3


def geometries(path: str) -> dict[str, np.ndarray]:
    """{geometry name: sorted vertex array}"""
    out, name = {}, None
    for rec, props in fbx_read.records(path)[0]:
        if rec == "Geometry" and len(props) >= 2:
            name = props[1].split(b"\x00")[0].decode()
        elif rec == "Vertices" and name is not None:
            v = np.round(np.array(props[0], float).reshape(-1, 3), 3)      # round first: a sort is thrown by float noise
            out[name] = v[np.lexsort(v.T)]
    return out


def compare(a: dict, b: dict) -> list[str]:
    diffs = [f"only in baseline: {n}" for n in sorted(a.keys() - b.keys())]
    diffs += [f"only in new: {n}" for n in sorted(b.keys() - a.keys())]
    for n in sorted(a.keys() & b.keys()):
        if a[n].shape != b[n].shape:
            diffs.append(f"{n}: {len(a[n])} vertices, now {len(b[n])}")
        elif (d := float(np.abs(a[n] - b[n]).max())) > TOLERANCE:
            diffs.append(f"{n}: moved by up to {d:.5f}")
    return diffs


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    a, b = geometries(sys.argv[1]), geometries(sys.argv[2])
    diffs = compare(a, b)
    print("\n".join(diffs) if diffs else f"match: {len(a)} meshes, {sum(len(v) for v in a.values()):,} vertices")
    return 1 if diffs else 0


if __name__ == "__main__":
    raise SystemExit(main())
