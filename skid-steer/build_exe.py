"""Build "SkidSteer-for-Expeditions.exe": the tool and the built plugin as one Windows program, so nobody needs Python.

    plugin\\build.bat              -> plugin\\build\\version.dll (needs Visual Studio with the C++ tools)
    python build_exe.py           -> out/SkidSteer-for-Expeditions.exe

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
NAME = "SkidSteer-for-Expeditions"


def main() -> int:
    dll = HERE / "plugin" / "build" / "version.dll"
    if not dll.is_file():
        print(f"{dll} is missing: run plugin\\build.bat first")
        return 1
    if STAGE.exists():
        shutil.rmtree(STAGE)
    (STAGE / "saber").mkdir(parents=True)
    (STAGE / "plugin").mkdir()
    shutil.copy2(HERE / "add_skid_steer.py", STAGE / "add_skid_steer.py")
    for f in ("__init__.py", "gamepaths.py"):
        shutil.copy2(HERE / "saber" / f, STAGE / "saber" / f)
    shutil.copy2(dll, STAGE / "plugin" / "version.dll")
    shutil.copy2(HERE / "plugin" / "SherpSkid.ini", STAGE / "plugin" / "SherpSkid.ini")
    sep = ";"
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--console", "--name", NAME,
            "--distpath", str(HERE / "out"), "--workpath", str(STAGE / "work"), "--specpath", str(STAGE),
            "--paths", str(STAGE), "--hidden-import", "saber.gamepaths",
            "--add-data", f"{STAGE / 'plugin' / 'version.dll'}{sep}plugin",
            "--add-data", f"{STAGE / 'plugin' / 'SherpSkid.ini'}{sep}plugin",
            *[a for m in ("numpy", "scipy", "matplotlib", "pandas", "torch", "cv2", "pytest", "PIL")
              for a in ("--exclude-module", m)]]
    r = subprocess.run(args + [str(STAGE / "add_skid_steer.py")], capture_output=True, text=True)
    exe = HERE / "out" / f"{NAME}.exe"
    if r.returncode or not exe.is_file():
        print(r.stdout[-2000:], r.stderr[-3000:])
        return 1
    shutil.rmtree(STAGE, ignore_errors=True)
    print(f"built {exe} ({exe.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
