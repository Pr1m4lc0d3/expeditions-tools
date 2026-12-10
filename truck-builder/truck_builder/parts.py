"""Turn a segmented model into a game-size body.

    python -m truck_builder.parts <parts.glb> <parts.json> <out.glb>

parts.json:
    {"remove": [5, 6, 7, 11], "budget": 160000, "keep": {"8": 1.5}}

remove: part numbers that don't belong on the body (wheels, running gear).
budget: vertices for the whole body. Each part gets its share; "keep" gives a part more or less of
its share, for panels the eye reads closely. Tiny parts stay whole, and scraps of a few vertices go.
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

BLENDER = Path(__file__).with_name("parts_blender.py")


def run(glb: Path, plan: dict, out: Path) -> str:
    spec = {"glb": str(glb), "out": str(out), "remove": plan["remove"], "budget": plan["budget"], "keep": plan.get("keep", {}),
            "scrap_below": plan.get("scrap_below", 20), "floor_verts": plan.get("floor_verts", 200)}
    with tempfile.TemporaryDirectory() as tmp:
        sp = Path(tmp) / "spec.json"
        sp.write_text(json.dumps(spec), encoding="utf-8")
        r = subprocess.run([str(gamepaths.blender()), "-b", "--factory-startup", "-P", str(BLENDER), "--", str(sp)],
                           capture_output=True, text=True, timeout=1500)
    lines = [x for x in r.stdout.splitlines() if x.startswith(("PARTS IN", "KEPT", "REDUCED"))]
    print("\n".join(lines))
    if r.returncode or "PARTS OK" not in r.stdout:
        print(r.stdout[-1500:], r.stderr[-1000:])
        raise SystemExit("Blender failed in the parts step")
    return "\n".join(lines)


def main() -> int:
    if len(sys.argv) != 4:
        print(__doc__)
        return 2
    run(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")), Path(sys.argv[3]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
