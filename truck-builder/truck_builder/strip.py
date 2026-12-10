"""Take the parts a generated model should not keep: its wheels, spare, rack.

    python -m truck_builder.strip <model.glb> <rules.json> <out.glb>

Generated models come as many separate pieces: a piece goes when ALL of it lies inside a rule's
shape. "wheel_wells": true measures and clears each well and closes it with a tub (wells.py). Rules, in
metres (X forward, Y left, Z up, lowest point 0, centred on the length):

    {"length": 4.8, "front": "-y", "rules": [
        {"kind": "wheel", "x": 1.58, "z": 0.44, "r": 0.47, "y_out": 0.58},   cylinder across the truck
        {"kind": "disc", "y": -0.22, "z": 1.2, "r": 0.5, "x_max": -1.95},    cylinder along the truck
        {"kind": "above", "z": 1.655}]}                                      all of it over this height
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from . import paths

paths.setup()
from saber import gamepaths  # noqa: E402

BLENDER = Path(__file__).with_name("strip_blender.py")


def to_truck_space(v: np.ndarray, length: float, front: str) -> np.ndarray:
    fx, fy = {"-y": (-v[:, 1], v[:, 0]), "+y": (v[:, 1], -v[:, 0]), "+x": (v[:, 0], v[:, 1]), "-x": (-v[:, 0], -v[:, 1])}[front]
    p = np.column_stack((fx, fy, v[:, 2]))
    p = p * (length / np.ptp(p[:, 0]))
    p[:, 0] -= (p[:, 0].max() + p[:, 0].min()) / 2
    p[:, 2] -= p[:, 2].min()
    return p


def pieces(tris: np.ndarray, n: int) -> np.ndarray:
    """piece number per vertex"""
    a = np.r_[tris[:, 0], tris[:, 1]]
    b = np.r_[tris[:, 1], tris[:, 2]]
    return connected_components(coo_matrix((np.ones(len(a), bool), (a, b)), shape=(n, n)), directed=False)[1]


def fit_circle(x: np.ndarray, z: np.ndarray) -> tuple[float, float, float]:
    """(centre x, centre z, radius), least squares"""
    a = np.column_stack((2 * x, 2 * z, np.ones(len(x))))
    cx, cz, c = np.linalg.lstsq(a, x * x + z * z, rcond=None)[0]
    return float(cx), float(cz), float(np.sqrt(c + cx * cx + cz * cz))


def find_wheels(p: np.ndarray) -> list[dict]:
    """Wheel rules from the tyres themselves. Tyres are what touch the ground, so the two groups of
    low points along the truck are the axles. Each tyre's circle is fitted through its lower edge in
    the side view, the lowest point in each 2 cm of length, leaving out the flat where it meets the
    ground and anything above the axle, where the fender starts."""
    half = np.abs(p[:, 1]).max()
    outer = p[np.abs(p[:, 1]) > 0.6 * half]
    xs = np.sort(outer[outer[:, 2] < 0.10, 0])
    if len(xs) < 20:
        raise SystemExit("no tyres found on the ground")
    gap = int(np.argmax(np.diff(xs)))
    if np.diff(xs)[gap] < 0.5:
        raise SystemExit("found one group of ground points, not two axles")
    rules = []
    for g in (xs[gap + 1:], xs[:gap + 1]):
        mid = (g.max() + g.min()) / 2
        near = outer[np.abs(outer[:, 0] - mid) < 0.6]
        bins = np.floor((near[:, 0] - mid) / 0.02).astype(int)
        lows = np.array([near[bins == b][near[bins == b][:, 2].argmin()] for b in np.unique(bins)])
        edge = lows[(lows[:, 2] > 0.04) & (lows[:, 2] < 0.32)]
        if len(edge) < 12:
            raise SystemExit("too little of a tyre's edge to fit a circle")
        cx, cz, r = fit_circle(edge[:, 0], edge[:, 2])
        rules.append({"kind": "wheel", "x": cx, "z": cz, "r": r + 0.03, "y_out": float(0.58 * half)})
    return rules


def inside(rule: dict, p: np.ndarray) -> bool:
    """Does all of piece p lie inside this rule's shape?"""
    if rule["kind"] == "wheel":
        return bool(np.hypot(p[:, 0] - rule["x"], p[:, 2] - rule["z"]).max() < rule["r"] and np.abs(p[:, 1]).min() > rule["y_out"])
    if rule["kind"] == "disc":
        return bool(p[:, 0].max() < rule["x_max"] and np.hypot(p[:, 1] - rule["y"], p[:, 2] - rule["z"]).max() < rule["r"])
    if rule["kind"] == "above":
        return bool(p[:, 2].min() > rule["z"])
    raise ValueError(f"unknown rule {rule['kind']}")


def select(p: np.ndarray, lab: np.ndarray, rules: list[dict]) -> tuple[np.ndarray, dict]:
    """(vertex mask of what goes, {rule index: pieces taken})"""
    order = np.argsort(lab, kind="stable")
    ends = np.searchsorted(lab[order], np.arange(lab.max() + 2))
    gone = np.zeros(lab.max() + 1, bool)
    taken: dict[int, int] = {}
    for i in range(len(gone)):
        piece = p[order[ends[i]:ends[i + 1]]]
        for k, rule in enumerate(rules):
            if inside(rule, piece):
                gone[i] = True
                taken[k] = taken.get(k, 0) + 1
                break
    mask = gone[lab]
    return mask, taken


def transform(v: np.ndarray, length: float, front: str) -> dict:
    """What to_truck_space did, for putting truck-space points back on the model."""
    fx = {"-y": -v[:, 1], "+y": v[:, 1], "+x": v[:, 0], "-x": -v[:, 0]}[front]
    a = length / np.ptp(fx)
    return {"scale": float(a), "x0": float((fx.max() + fx.min()) / 2 * a), "z0": float(v[:, 2].min()), "front": front}


def run(glb: Path, rules: dict, out: Path) -> dict:
    from . import wells
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        def blender(mode: str) -> None:
            r = subprocess.run([str(gamepaths.blender()), "-b", "--factory-startup", "-P", str(BLENDER), "--", mode, str(glb), str(tmp), str(out)],
                               capture_output=True, text=True, timeout=900)
            if r.returncode or "STRIP OK" not in r.stdout:
                print(r.stdout[-1500:], r.stderr[-1000:])
                raise SystemExit("Blender failed in the strip step")
        blender("dump")
        with np.load(tmp / "mesh.npz") as d:
            v, uv = d["V"], d["UV"]
            p = to_truck_space(v, rules["length"], rules["front"])
            lab = pieces(d["T"], len(p))
        mask, taken = select(p, lab, rules.get("rules", []))
        report = {"pieces": int(lab.max()) + 1, "vertices": len(p), "per_rule": taken}
        if rules.get("wheel_wells"):
            gone, tubs, info = wells.plan(p, lab)
            mask |= gone
            report.update(info)
            # the tubs take their colour from the tyre rubber: a texel at the middle of the tread
            w = tubs[0]
            rad = np.hypot(p[:, 0] - w["x"], p[:, 2] - w["z"])
            tread = (np.abs(rad - w["r"]) < 0.01) & (w["side"] * p[:, 1] > 0.8)
            (tmp / "tubs.json").write_text(json.dumps({"tubs": tubs, "to_model": transform(v, rules["length"], rules["front"]),
                                                       "dark_uv": np.median(uv[tread], axis=0).tolist()}), encoding="utf-8")
        np.save(tmp / "gone.npy", mask)
        blender("delete")
    report["removed_vertices"] = int(mask.sum())
    print(json.dumps(report))
    return report


def main() -> int:
    if len(sys.argv) != 4:
        print(__doc__)
        return 2
    run(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")), Path(sys.argv[3]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
