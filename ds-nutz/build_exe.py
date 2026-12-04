"""Build "DsNutz-for-Truck-Mods.exe": the tool as one Windows program, so nobody needs Python.

    python build_exe.py            -> out/DsNutz-for-Truck-Mods.exe

Needs PyInstaller (pip install pyinstaller). Build it from a CLEAN checkout of a commit (git worktree), never
from a working tree with other people's uncommitted edits.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE / "out" / "stage"
NAME = "DsNutz-for-Truck-Mods"     # GitHub turns an apostrophe in a release file name into dots
SPEC_NAME = "DsNutzForTruckMods"     # an apostrophe breaks PyInstaller's spec file: build plain, rename after


def main() -> int:
    if STAGE.exists():
        shutil.rmtree(STAGE)
    (STAGE / "saber").mkdir(parents=True)
    shutil.copy2(HERE / "add_ds_nutz.py", STAGE / "add_ds_nutz.py")
    for f in ("__init__.py", "gamepaths.py", "stock_mesh.py"):
        shutil.copy2(HERE / "saber" / f, STAGE / "saber" / f)
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--console", "--name", SPEC_NAME,
            "--distpath", str(HERE / "out"), "--workpath", str(STAGE / "work"), "--specpath", str(STAGE),
            "--paths", str(STAGE), "--hidden-import", "saber.gamepaths", "--hidden-import", "saber.stock_mesh",
            *[a for m in ("scipy", "matplotlib", "pandas", "torch", "cv2", "pytest") for a in ("--exclude-module", m)]]
    if (HERE / "ds_nutz.ico").is_file():
        args += ["--icon", str(HERE / "ds_nutz.ico")]
    r = subprocess.run(args + [str(STAGE / "add_ds_nutz.py")], capture_output=True, text=True)
    built = HERE / "out" / f"{SPEC_NAME}.exe"
    if r.returncode or not built.is_file():
        print(r.stdout[-2000:], r.stderr[-3000:])
        return 1
    exe = HERE / "out" / f"{NAME}.exe"
    exe.unlink(missing_ok=True)
    built.rename(exe)
    shutil.rmtree(STAGE, ignore_errors=True)
    print(f"built {exe} ({exe.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
