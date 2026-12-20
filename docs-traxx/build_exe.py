"""Build "DocsTraxx-for-Expeditions.exe": the tool and the built plugin as one Windows program, so nobody needs Python.

    plugin\\build.bat              -> plugin\\build\\hid.dll (needs Visual Studio with the C++ tools)
    python build_exe.py           -> out/DocsTraxx-for-Expeditions.exe

Needs PyInstaller (pip install pyinstaller). Build it from a CLEAN checkout of a commit (git worktree).
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE / "out" / "stage"
NAME = "DocsTraxx-for-Expeditions"


def main() -> int:
    dll = HERE / "plugin" / "build" / "hid.dll"
    if not dll.is_file():
        print(f"{dll} is missing: run plugin\\build.bat first")
        return 1
    if STAGE.exists():
        shutil.rmtree(STAGE)
    (STAGE / "plugin").mkdir(parents=True)
    shutil.copy2(HERE / "docs_traxx.py", STAGE / "docs_traxx.py")
    shutil.copy2(dll, STAGE / "plugin" / "hid.dll")
    for f in ("TrackPlugin.ini", "TrackPlugin_mt65.txt"):
        shutil.copy2(HERE / "plugin" / f, STAGE / "plugin" / f)
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--console", "--name", NAME,
            "--distpath", str(HERE / "out"), "--workpath", str(STAGE / "work"), "--specpath", str(STAGE)]
    for f in ("hid.dll", "TrackPlugin.ini", "TrackPlugin_mt65.txt"):
        args += ["--add-data", f"{STAGE / 'plugin' / f};plugin"]
    args += [a for m in ("numpy", "scipy", "matplotlib", "pandas", "torch", "cv2", "pytest", "PIL", "trimesh")
             for a in ("--exclude-module", m)]
    r = subprocess.run(args + [str(STAGE / "docs_traxx.py")], capture_output=True, text=True)
    exe = HERE / "out" / f"{NAME}.exe"
    if r.returncode or not exe.is_file():
        print(r.stdout[-2000:], r.stderr[-3000:])
        return 1
    shutil.rmtree(STAGE, ignore_errors=True)
    print(f"built {exe} ({exe.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
