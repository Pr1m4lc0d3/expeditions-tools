"""Fit a generated body's big panels to clean surfaces, in place.

    python -m truck_builder.panels <parts.glb> <panels.json> <body length, m> <model length> <out.glb>

panels.json lists each panel: axis ("top" or "side"), box, deg, and optional out (keep-outs), keep
(emblems, for repaint.py), side, parts. Run before parts.py, and bake from the result.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from . import paths

paths.setup()
from saber import gamepaths  # noqa: E402

BLENDER = Path(__file__).with_name("panels_blender.py")
SKIN = [0, 2, 9, 34, 13, 15, 16, 19, 27, 8, 63, 59, 62]


def run(glb: Path, panels: list, scale: float, out: Path, skin: list = SKIN, bright: float = 0.55) -> None:
    spec = {"glb": str(glb), "out": str(out), "scale": scale, "bright": bright, "skin": skin, "panels": panels}
    with tempfile.TemporaryDirectory() as tmp:
        sp = Path(tmp) / "spec.json"
        sp.write_text(json.dumps(spec), encoding="utf-8")
        r = subprocess.run([str(gamepaths.blender()), "-b", "--factory-startup", "-P", str(BLENDER), "--", str(sp)],
                           capture_output=True, text=True, timeout=900)
    print("\n".join(x for x in r.stdout.splitlines() if x.startswith("PANEL ")))
    if "PANELS OK" not in r.stdout:
        print(r.stdout[-1500:], r.stderr[-800:])
        raise SystemExit("Blender failed in the panels step")


def main() -> int:
    if len(sys.argv) != 6:
        print(__doc__)
        return 2
    a = sys.argv[1:]
    run(Path(a[0]), json.loads(Path(a[1]).read_text(encoding="utf-8")), float(a[2]) / float(a[3]), Path(a[4]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
