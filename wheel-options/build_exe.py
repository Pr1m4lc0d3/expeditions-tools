"""Build "Wheel Options.exe" -> out/ (pip install pyinstaller)"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
r = subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed", "--name", "Wheel Options",
                    "--distpath", str(OUT), "--workpath", str(OUT / "work"), "--specpath", str(OUT / "work"),
                    "--paths", str(HERE), "--hidden-import", "window", "--add-data", f"{HERE / 'catalog.json'};.", "--add-data", f"{HERE / 'rim_sets.json'};.",
                    *[a for m in ("numpy", "scipy", "matplotlib", "pandas", "torch", "cv2", "PIL", "pytest")
                      for a in ("--exclude-module", m)], str(HERE / "wheel_options.py")], capture_output=True, text=True)
if r.returncode:
    raise SystemExit(r.stderr[-3000:])
shutil.rmtree(OUT / "work")
exe = OUT / "Wheel Options.exe"
print(f"built {exe} ({exe.stat().st_size / 1e6:.1f} MB)")
