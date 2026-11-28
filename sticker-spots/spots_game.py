"""Everything sticker_spots.py needs from the game and the disk, in one small file so the tool ships on its own:
where the game and the player's Expeditions folder are, whether the game is running, and safe pak reading and
writing. Python 3.10+, standard library only.
"""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import struct
import subprocess
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE / "kit"                      # kit/meshes/sk_grid.mesh: the flat grid every sticker patch is bent from


# ------------------------------------------------------------------ where things are
def documents() -> Path:
    """the real Documents folder, OneDrive-redirected or not"""
    try:
        import ctypes
        from ctypes import wintypes
        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
            return Path(buf.value)
    except Exception:                       # noqa: BLE001
        pass
    for cand in (Path.home() / "Documents", Path.home() / "OneDrive" / "Documents"):
        if (cand / "My Games").is_dir():
            return cand
    return Path.home() / "Documents"


def base_dir() -> Path:
    """Documents\\My Games\\Expeditions\\base (mods, saves, profiles)"""
    env = os.environ.get("STICKER_SPOTS_BASE")
    return Path(env) if env else documents() / "My Games" / "Expeditions" / "base"


def mods_dir() -> Path:
    return base_dir() / "Mods" / ".modio" / "mods"


def looks_like_install(p: Path) -> bool:
    return (p / "preload" / "paks" / "client" / "initial.pak").is_file()


def find_game() -> Path | None:
    """the game's install folder: Epic first, then every Steam library"""
    for m in glob.glob(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests\*.item"):
        try:
            d = json.load(open(m, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if "Expeditions" in d.get("DisplayName", "") and looks_like_install(Path(d.get("InstallLocation", ""))):
            return Path(d["InstallLocation"])
    libs = []
    for v in (r"C:\Program Files (x86)\Steam\steamapps\libraryfolders.vdf",
              r"C:\Program Files\Steam\steamapps\libraryfolders.vdf"):
        try:
            libs += [Path(p.replace("\\\\", "\\")) for p in
                     re.findall(r'"path"\s+"([^"]+)"', open(v, encoding="utf-8").read())]
        except OSError:
            pass
    for lib in libs:
        for cand in (lib / "steamapps" / "common").glob("*xpedition*"):
            if looks_like_install(cand):
                return cand
    return None


def client() -> Path:
    """the game's client paks folder (shared.pak holds the stock sticker list)"""
    env = os.environ.get("STICKER_SPOTS_CLIENT")
    if env:
        return Path(env)
    g = find_game()
    if not g:
        raise SystemExit("Expeditions was not found on this PC (Epic or Steam). "
                         "Set STICKER_SPOTS_CLIENT to <game>\\preload\\paks\\client.")
    return g / "preload" / "paks" / "client"


def game_running() -> bool:
    out = subprocess.run(["tasklist"], capture_output=True, text=True).stdout.lower()
    return "expeditions.exe" in out or "expeditionseditor.exe" in out


# ------------------------------------------------------------------ paks and meshes
def read_pak(path: str | Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist()}


def validate_pak(path: str | Path) -> int:
    """inflate every member; raises if any is bad"""
    with zipfile.ZipFile(path) as z:
        bad = z.testzip()
        if bad:
            raise SystemExit(f"corrupt member in {path}: {bad}")
        return len(z.namelist())


def write_pak(path: str | Path, members: dict[str, bytes]) -> None:
    """A pak the game reads: fresh ZipInfo per member (copied extra fields make the engine skip a member).
    Written to <pak>.writing and checked first, so an interrupted write never leaves a cut-off pak. Some mod
    folders carry a Deny-Delete guard, and a swap counts as a delete there: then the checked copy is written INTO
    the pak, and the temp stays as the recovery copy until the pak reads back whole."""
    path = str(path)
    tmp = f"{path}.writing"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for name, data in members.items():
            zi = zipfile.ZipInfo(name)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o600 << 16
            z.writestr(zi, data)
    if validate_pak(tmp) != len(members):
        raise SystemExit(f"{tmp}: wrote the wrong number of members; the mod is untouched")
    for i in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError as e:
            if getattr(e, "winerror", None) == 5 and os.path.exists(path):
                shutil.copyfile(tmp, path)
                if validate_pak(path) != len(members):
                    raise SystemExit(f"{path}: copy-in incomplete; the full pak is kept at {tmp}")
                os.remove(tmp)
                return
            if i == 19:
                raise SystemExit(f"{Path(path).name} stayed locked; close the game, editor and launcher. "
                                 f"The finished pak is kept at {tmp}")
            time.sleep(0.5)


def split_mesh(blob: bytes) -> tuple[str, bytes]:
    """[u32 len][xml][geometry] -> (xml, geometry)"""
    n = struct.unpack_from("<I", blob, 0)[0]
    return blob[4:4 + n].decode("utf-8", "replace"), blob[4 + n:]


def join_mesh(xml: str, geometry: bytes) -> bytes:
    xb = xml.encode("utf-8")
    return struct.pack("<I", len(xb)) + xb + geometry
