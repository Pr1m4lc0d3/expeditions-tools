"""Measure a truck body from its model.

    python -m truck_builder.measure recipes/wanderer.json          # print the measurements
    python -m truck_builder.measure recipes/wanderer.json --check  # and compare to the recipe's own values
"""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from . import paths, recipe

paths.setup()
from saber import gamepaths  # noqa: E402

SCRIPT = Path(__file__).with_name("measure_blender.py")


class MeasureError(RuntimeError):
    """A measurement the truck needs could not be taken; the message says which."""


def measure(body_glb: Path, length: float, front: str = "-y", centre: bool = True, need_cab: bool = True) -> dict:
    """Ray-measure a body. length is the truck's body length in metres, which sets the scale."""
    with tempfile.TemporaryDirectory() as tmp:
        sp = Path(tmp) / "spec.json"
        sp.write_text(json.dumps({"body_glb": str(body_glb), "front": front, "length": length, "centre": centre}), encoding="utf-8")
        run = subprocess.run([str(gamepaths.blender()), "-b", "--factory-startup", "-P", str(SCRIPT), "--", str(sp)],
                             capture_output=True, text=True, timeout=600)
    line = next((x for x in run.stdout.splitlines() if x.startswith("MEASURED ")), None)
    if line is None:
        print(run.stdout[-2000:], run.stderr[-1500:])
        raise MeasureError("Blender gave no measurements")
    m = json.loads(line[len("MEASURED "):])
    checks = [("two wheel arches", len(m["arches"]) == 2), ("floor", m.get("floor") is not None)]
    if need_cab:
        checks += [("windscreen", "windscreen" in m), ("cab floor", m.get("cab_floor") is not None)]
    missing = [k for k, ok in checks if not ok]
    if missing:
        raise MeasureError("could not measure: " + ", ".join(missing))
    return m


def proven(r) -> list[tuple[str, float, float, float]]:
    """(what, the recipe's value, how close a measurement must come, metres) for a truck whose
    recipe holds values proven in game. Measured space starts at the body's lowest point, so
    heights get edge added."""
    return [("body scale", r.sb, 0.02), ("front arch x", r.hub_f_x, 0.05), ("rear arch x", r.hub_r_x, 0.05),
            ("arch top", r.arch_rise, 0.05), ("floor", r.floor, 0.01), ("cab floor", 1.215, 0.02),
            ("windscreen x at foot", 2.3199, 0.01), ("windscreen x at head", 1.9971, 0.01),
            ("window inner edge", 0.04, 0.03), ("window outer edge", 1.06, 0.03)]


def values(m: dict, r) -> dict:
    """The same quantities from a measurement"""
    w = m["windscreen"]
    at = lambda z: w["x_at_0"] + w["dx_dz"] * (z - r.edge)
    return {"body scale": m["scale"], "front arch x": m["arches"][0]["x"], "rear arch x": m["arches"][1]["x"],
            "arch top": (m["arches"][0]["top"] + m["arches"][1]["top"]) / 2, "floor": m["floor"] + r.edge,
            "cab floor": m["cab_floor"] + r.edge, "windscreen x at foot": at(1.5745), "windscreen x at head": at(2.5263),
            "window inner edge": w["y_in"], "window outer edge": w["y_out"]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("recipe")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    r = recipe.load(a.recipe)
    m = measure(r.body_glb, r.body_length, r.body_front, centre=not a.check)
    if not a.check:
        print(json.dumps(m, indent=1))
        return 0
    got, failed = values(m, r), 0
    for name, want, tol in proven(r):
        ok = abs(got[name] - want) <= tol
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name:<22} measured {got[name]:7.3f}   proven {want:7.3f}   within {tol}")
    print(f"side openings: {m['side_openings']}; cab half width {m['cab_half_width']}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
