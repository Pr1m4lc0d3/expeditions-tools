"""Picture in, game-ready GLB out, with whichever 3D generator you use.

    python generate_model.py concept.png --name my_shed --with tripo
    python generate_model.py concept.png --name my_shed --with meshy

Then bring the GLB into the game:
    python ../map-models/import_model.py <the GLB it prints> --name my_shed --height 4

Every generator here is a paid outside service with its own account (README.md,
"Before you install"). Each one's route is the one proven in game:

  meshy   High Detail generate (30 credits), then a remesh to 30,000 triangles
          (5 credits), which keeps the original texture. Never decimate a Meshy model
          in Blender: the texture scrambles. API key, no browser.
  tripo   Tripo Studio "HD Model" in your signed-in Chrome (tripo_studio.py), 45
          credits with the settings it documents (2K texture, lighting removed,
          40,000 triangles), already inside the engine's 65,534 limit. Each result
          has a FREE RETRY: use `python tripo_studio.py retry --out <glb>` for a bad
          result instead of generating the same picture again.

To add another generator, add an entry to GENERATORS: a function that takes the
picture and a name and returns the GLB it made.

The picture matters more than the generator: one object on a plain background,
whole, no ground, drawn from a photograph of a real example where one exists.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from saber import gamepaths  # noqa: E402


def run(*cmd) -> None:
    r = subprocess.run([sys.executable, *map(str, cmd)], cwd=HERE)
    if r.returncode:
        raise SystemExit(f"{Path(str(cmd[0])).name} failed (exit {r.returncode})")


def meshy(image: Path, name: str) -> Path:
    store = gamepaths.meshy_store()
    run(HERE / "meshy.py", image, "--name", name)
    task = json.loads((store / f"{name}.json").read_text())["task_id"]
    run(HERE / "meshy.py", "--remesh", task, "--name", f"{name}_rm", "--polycount", "30000")
    return store / f"{name}_rm.glb"


def tripo(image: Path, name: str) -> Path:
    out = gamepaths.asset_store() / "tripo" / f"{name}.glb"
    run(HERE / "tripo_studio.py", "generate", image, "--out", out)
    return out


GENERATORS = {"meshy": meshy, "tripo": tripo}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image", type=Path)
    ap.add_argument("--name", required=True, help="lowercase letters, digits and underscores")
    ap.add_argument("--with", dest="gen", required=True, choices=sorted(GENERATORS))
    a = ap.parse_args()
    if not a.image.is_file():
        raise SystemExit(f"no such picture: {a.image}")
    glb = GENERATORS[a.gen](a.image.resolve(), a.name)
    if not glb.is_file():
        raise SystemExit(f"{a.gen} finished but {glb} is not there")
    print(f"\n{glb}\nnext: python ../map-models/import_model.py \"{glb}\" --name {a.name} --height <metres>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
