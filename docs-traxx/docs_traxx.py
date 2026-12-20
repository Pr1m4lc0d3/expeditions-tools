"""Doc's TRAXX: track units in place of the wheels, for Expeditions: A MudRunner Game (PC).

Three jobs, each with --remove:
  --vanilla               offer the Doc's TRAXX set on every stock scout-class truck: one marked line per truck file in the game's
                          initial.pak, sized from that truck's own default wheels (needs the Doc's TRAXX mod installed)
  --mod-dir D --truck T   the same for a truck in a mod you have installed (its own pak is edited, a copy kept)
  --xml F                 for modders: add the line to your own truck's source XML before you pack it; publish your
                          truck with Doc's TRAXX as a mod.io dependency
  --plugin                put the track plugin (hid.dll, TrackPlugin.ini, TrackPlugin_mt65.txt) next to Expeditions.exe
Add --plan to see what would change without writing. Close the game and the editor first.

    python docs_traxx.py --plugin
    python docs_traxx.py --vanilla [--plan] [--remove] [--game <install folder>] [--mod-id N]
    python docs_traxx.py --mod-dir "<...>\\.modio\\mods\\<id>" --truck <truck> [--plan] [--remove]
    python docs_traxx.py --xml "<your project>\\Media\\classes\\trucks\\<truck>.xml" --mod-id N [--remove]
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path

VERSION = "1.0.0"
SET = "docs_traxx_65"                         # the wheel set's file name in the mod: classes/wheels/docs_traxx_65.xml
MARK = "<!-- Doc's TRAXX 65 Series (docs_traxx.py) -->"
DATA = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
PLUGIN_FILES = ("hid.dll", "TrackPlugin.ini", "TrackPlugin_mt65.txt")

# The unit is sized like the first fit, the Scout 800: stock wheel Scale 0.45 -> unit 0.503 (19.8 in) radius, so every
# truck gets the unit at its own stock size x 1.118. Unit width 15.0 in (0.381 m) at that 0.503, so it scales too.
GROW = 0.503 / 0.45
UNIT_W_REL = 0.381 / 0.503
STOCK_W_REL = 0.58                            # a wheel set's Width when its file can't be read (wheels_medium_double)
# The 65 Series is a scout-class unit: only trucks whose file says TruckType="SCOUT" get it (owner, 2026-12-18).
# Bigger classes (OFFROAD, HEAVY) look wrong with a scaled-up 65 and wait for their own units.
CLASSES = {"SCOUT"}


def truck_class(x: str) -> str:
    m = re.search(r'TruckType="([^"]+)"', x)
    return m.group(1) if m else "?"


def need_class(x: str, name: str) -> None:
    if truck_class(x) not in CLASSES:
        raise Stop(f"{name} is a {truck_class(x)} truck; the Doc's TRAXX 65 Series is for scout-class trucks only.")
# sets other tools put in place of a stock set (Wheel Options / wheel library): their stock set's width stands for them
STAND_IN = {"wlib_scout800": "wheels_scout2", "wlib_actaeon": "wheels_medium_double_front", "wlib_c5": "wheels_scout2",
            "wlib_c5_khan317": "wheels_khan_317_sentinel", "wlib_l5": "wheels_scout2", "wlib_l6": "wheels_scout2",
            "wlib_dart": "wheels_scout_shiba_dart_srv", "wlib_raptor": "wheels_ford_f150_raptor",
            "wlib_y10": "wheels_scout_yar_87", "wlib_y10_pug": "wheels_scout_collie_PUG_293", "wlib_g6": "wheels_scout_yar_87",
            "wlib_m5": "wheels_scout_yar_87", "wlib_k6": "wheels_tuz_93_kelpie", "wlib_traun": "wheels_traun_br0d",
            "wlib_f450": "wheels_ford_f450_limited"}


class Stop(Exception):
    """a plain-language reason to stop"""


def stem(n: str) -> str:
    return n.replace("\\", "/").split("/")[-1].rsplit(".", 1)[0]


# ---- the game (from wheel-options 0.2.0) --------------------------------------------------------------------------
def find_game(hint: str | None = None) -> Path:
    """the folder that holds initial.pak"""
    import json
    places = [Path(hint)] if hint else []
    if not hint:
        man = Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Epic/EpicGamesLauncher/Data/Manifests"
        for f in man.glob("*.item") if man.is_dir() else ():
            try:
                places.append(Path(json.loads(f.read_text(encoding="utf-8"))["InstallLocation"]))
            except (ValueError, KeyError, OSError):
                pass
        steam = [Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Steam"]
        vdf = steam[0] / "steamapps/libraryfolders.vdf"
        if vdf.is_file():
            steam += [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', vdf.read_text("utf-8", "replace"))]
        for s in steam:
            places += list((s / "steamapps/common").glob("*xpeditions*"))
        for d in "CDEFGH":
            for g in ("Games", "Epic Games", "Program Files/Epic Games", "SteamLibrary/steamapps/common"):
                base = Path(f"{d}:/{g}")
                places += list(base.glob("*xpeditions*")) if base.is_dir() else []
    for p in places:
        for q in (p / "preload/paks/client", p / "Content/preload/paks/client", p):
            if (q / "initial.pak").is_file() and (hint or "xpeditions" in str(p).lower()):
                return q
    raise Stop("Expeditions wasn't found. Give the game's install folder with --game.")


def bin_dir(paks: Path) -> Path:
    for b in (paks.parents[2] / "Sources/Bin", paks.parents[2] / "Bin", paks.parents[2]):
        if (b / "Expeditions.exe").is_file():
            return b
    raise Stop("Expeditions.exe wasn't found next to the game's paks.")


def running() -> list[str]:
    out = subprocess.run(["tasklist"], capture_output=True, text=True, creationflags=0x08000000).stdout.lower()
    return [n for n in ("Expeditions.exe", "ExpeditionsEditor.exe") if re.search(rf"^{n.lower()}\s", out, re.M)]


def need_closed() -> None:
    r = running()
    if r:
        raise Stop(f"Close {' and '.join(r)} first.")


def mods_folders() -> list[Path]:
    home = Path(os.path.expanduser("~"))
    docs = {home / "Documents", home / "OneDrive/Documents"}
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            docs.add(Path(os.path.expandvars(winreg.QueryValueEx(k, "Personal")[0])))
    except OSError:
        pass
    return [d / "My Games/Expeditions/base/Mods/.modio/mods" for d in docs]


def mod_id(folders=None) -> str:
    """the mod.io id of the installed Doc's TRAXX mod: the numbered mod folder whose pak holds our wheel set"""
    for d in folders if folders is not None else mods_folders():
        for f in sorted(d.glob("*/*.pak")) if d.is_dir() else ():
            if f.parent.name.isdigit() and f.name != "pc.pak":
                try:
                    with zipfile.ZipFile(f) as z:
                        if f"classes/wheels/{SET}.xml" in z.namelist():
                            return f.parent.name
                except (OSError, zipfile.BadZipFile):
                    pass
    raise Stop("The Doc's TRAXX mod isn't installed. Subscribe to it on mod.io (or install it) first: a truck that "
               "names a wheel set the game can't find hides the other added sets too.")


# ---- the line ----------------------------------------------------------------------------------------------------
def strip(xml: str) -> str:
    """the truck file without our line (and its mark)"""
    nl = "\r\n" if "\r\n" in xml else "\n"
    while MARK in xml:
        a = xml.rfind(nl, 0, xml.index(MARK)) + len(nl)
        b = xml.index(nl, xml.index("<CompatibleWheels", a)) + len(nl)
        xml = xml[:a] + xml[b:]
    return xml


def size(xml: str, widths: dict[str, float]) -> tuple[float, float, str]:
    """(Scale, OffsetZ, default set) for the unit on this truck, from its default wheels' line"""
    dw = re.search(r'DefaultWheelType="([^"]+)"', xml)
    if not dw:
        raise Stop("no DefaultWheelType")
    lines = [m.group(0) for m in re.finditer(r"<CompatibleWheels\b[^>]*/>", xml)]
    line = next((l for l in lines if f'Type="{dw.group(1)}"' in l), None)
    if not line and len(lines) == 1:      # default set not listed (the IR '69 Bronco): size from its one wheel set
        line = lines[0]
    if not line:
        raise Stop(f"no CompatibleWheels line for its default set {dw.group(1)}")
    num = lambda k, d: float(re.search(k + r'="([^"]+)"', line).group(1)) if re.search(k + r'="([^"]+)"', line) else d
    s, z = num("Scale", 1.0), num("OffsetZ", 0.0)
    base = re.sub(r"_\d+$", "", dw.group(1))
    w = widths.get(dw.group(1)) or widths.get(STAND_IN.get(base, ""), STOCK_W_REL)
    scale = round(s * GROW, 3)
    # keep the inner face where the stock tire's is: the centre moves out by half the extra width (OffsetZ + = outward)
    off = round(z + (UNIT_W_REL * scale - w * s) / 2, 3)
    return scale, off, dw.group(1)


def add(xml: str, scale: float, off: float, mid: str) -> str:
    xml = strip(xml)
    nl = "\r\n" if "\r\n" in xml else "\n"
    lines = list(re.finditer(r"([ \t]*)<CompatibleWheels\b[^>]*/>[^\n]*\n", xml))
    if not lines:
        raise Stop("no CompatibleWheels line to follow")
    m = lines[-1]
    new = f'{m.group(1)}{MARK}{nl}{m.group(1)}<CompatibleWheels OffsetZ="{off:.3f}" Scale="{scale:.3f}" Type="{SET}_{mid}" />{nl}'
    return xml[:m.end()] + new + xml[m.end():]


def widths_of(z: zipfile.ZipFile) -> dict[str, float]:
    out = {}
    for n in z.namelist():
        if re.search(r"classes/wheels/[^/]+\.xml$", n):
            m = re.search(rb'<TruckWheels\b[^>]*?\bWidth="([0-9.]+)"', z.read(n))
            if m:
                out[stem(n)] = float(m.group(1))
    return out


# ---- writing a pak (from wheel-options 0.2.0): one member at a time, checked in a copy, then swapped in ----------
def splice(data: bytearray, member: str, payload: bytes) -> bytearray:
    i = data.rfind(b"PK\5\6")
    n, _, cd = struct.unpack("<HII", data[i + 10:i + 20])
    p, rows = cd, []
    for _ in range(n):
        if data[p:p + 4] != b"PK\1\2":
            raise Stop("The pak's index isn't laid out as expected.")
        meth, = struct.unpack_from("<H", data, p + 10)
        csz, = struct.unpack_from("<I", data, p + 20)
        nl, el, cl = struct.unpack_from("<HHH", data, p + 28)
        lho, = struct.unpack_from("<I", data, p + 42)
        rows.append((p, bytes(data[p + 46:p + 46 + nl]).decode("utf-8", "replace").replace("\\", "/"), meth, csz, lho))
        p += 46 + nl + el + cl
    hit = [r for r in rows if r[1] == member]
    if len(hit) != 1 or hit[0][2] not in (0, 8):
        raise Stop(f"{member}: not found once in the pak.")
    cen, _, meth, csz, lh = hit[0]
    if data[lh:lh + 4] != b"PK\3\4" or data[lh + 6] & 8:
        raise Stop(f"{member}: its header isn't laid out as expected.")
    a, b = struct.unpack_from("<HH", data, lh + 26)
    start = lh + 30 + a + b
    blob = payload
    if meth == 8:
        co = zlib.compressobj(9, zlib.DEFLATED, -15)
        blob = co.compress(payload) + co.flush()
    if start + csz > cd:
        raise Stop("The pak isn't laid out as expected.")
    d = len(blob) - csz
    data[start:start + csz] = blob
    head = struct.pack("<III", zlib.crc32(payload), len(blob), len(payload))
    data[lh + 14:lh + 26] = head
    data[cen + d + 16:cen + d + 28] = head
    for q, _, _, _, off in rows:
        if off > lh:
            struct.pack_into("<I", data, q + d + 42, off + d)
    struct.pack_into("<I", data, i + d + 16, cd + d)
    return data


def write_members(pak: Path, new: dict[str, str], align: int = 4096) -> int:
    with zipfile.ZipFile(pak) as z:
        before = {i.filename: i.CRC for i in z.infolist()}
        todo = {m: x.encode("utf-8") for m, x in new.items()}
        todo = {m: x for m, x in todo.items() if z.read(m) != x}
    if not todo:
        return 0
    if shutil.disk_usage(pak.parent).free < pak.stat().st_size + 50_000_000:
        raise Stop("There isn't enough free space on that drive to make a checked copy.")
    stamp = pak.stat().st_mtime_ns
    data = bytearray(pak.read_bytes())
    for m, x in todo.items():
        data = splice(data, m, x)
    i = data.rfind(b"PK\5\6")
    data = data[:i + 22 + struct.unpack_from("<H", data, i + 20)[0]]
    if align:
        data += b"\0" * (-len(data) % align)
    tmp = pak.with_name(pak.name + ".docstraxx_tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        with zipfile.ZipFile(tmp) as z:
            after = {k.filename: k.CRC for k in z.infolist()}
            ok = z.testzip() is None and all(z.read(m) == x for m, x in todo.items())
        if not ok or {k: v for k, v in before.items() if k not in todo} != {k: v for k, v in after.items() if k not in todo}:
            raise Stop("The new pak failed its check, so nothing was changed.")
        if pak.stat().st_mtime_ns != stamp or running():
            raise Stop("The game was started or the pak changed meanwhile, so nothing was changed.")
        try:
            os.replace(tmp, pak)
        except PermissionError:
            # a pak its owner locked against delete/replace (DENY DE): overwrite it in place with the checked bytes,
            # then read it back; the caller keeps a copy of the original first (owner OK 12-18 16:38 for his Jeeps)
            with open(pak, "r+b") as f:
                f.write(data); f.truncate(); f.flush(); os.fsync(f.fileno())
            if pak.read_bytes() != bytes(data):
                raise Stop(f"{pak.name} did not read back the same after writing in place: restore it from the kept copy.")
    finally:
        tmp.unlink(missing_ok=True)
    return len(todo)


# ---- the jobs ----------------------------------------------------------------------------------------------------
def vanilla(paks: Path, mid: str | None, remove: bool, dry: bool) -> str:
    pak = paks / "initial.pak"
    out, notes = {}, []
    with zipfile.ZipFile(pak) as z:
        widths = widths_of(z)
        for n in z.namelist():
            if not re.search(r"classes/trucks/[^/]+\.xml$", n):
                continue
            x = z.read(n).decode("utf-8")
            if "<CompatibleWheels" not in x:
                continue
            if remove:
                if MARK in x:
                    out[n] = strip(x)
                continue
            if truck_class(x) not in CLASSES:
                continue
            try:
                s, o, d = size(x, widths)
            except Stop as e:
                notes.append(f"  {stem(n)}: left alone ({e})"); continue
            out[n] = add(x, s, o, mid)
            notes.append(f"  {stem(n):34s} default {d:34s} -> Scale {s:.3f} OffsetZ {o:+.3f}")
    if dry:
        return "\n".join(notes + [f"{len(out)} truck files would change (nothing written)"])
    need_closed()
    k = write_members(pak, out)
    return "\n".join(notes + [f"{k} truck files changed in {pak}" + (" (Doc's TRAXX removed)" if remove else "")])


def lift_members(z: zipfile.ZipFile, x: str) -> list[str]:
    """Replacement trucks a truck swaps to (lift kits): SuspensionSocket Type -> classes/suspensions/<Type>.xml ->
    TruckReplacement="<name>" -> classes/truck_replacements/<name>.xml. They need the set too, or a lift drops it."""
    names = set(z.namelist()); out = []
    for t in re.findall(r'<SuspensionSocket\b[^>]*?\bType="([^"]+)"', x):
        for n in names:
            if re.search(rf"classes/suspensions/{re.escape(t)}\.xml$", n):
                for r in re.findall(r'TruckReplacement="([^"]+)"', z.read(n).decode("utf-8", "replace")):
                    out += [m for m in names if re.search(rf"classes/truck_replacements/{re.escape(r)}\.xml$", m)]
    return sorted(set(out))


def mod_truck(mod_dir: Path, truck: str, mid: str | None, remove: bool, dry: bool, keep_dir: Path | None = None) -> str:
    paks = [p for p in sorted(mod_dir.glob("*.pak")) if p.name != "pc.pak"]
    for pak in paks:
        todo, notes = {}, []
        with zipfile.ZipFile(pak) as z:
            hit = [n for n in z.namelist() if re.search(rf"classes/trucks/{re.escape(truck)}\.xml$", n)]
            if not hit:
                continue
            x = z.read(hit[0]).decode("utf-8")
            if not remove:
                need_class(x, truck)
            widths = widths_of(z)
            for n in hit[:1] + lift_members(z, x):
                y = z.read(n).decode("utf-8")
                if remove:
                    new = strip(y)
                else:
                    s, o, d = size(y, widths)
                    new = add(y, s, o, mid)
                    notes.append(f"  {n}: Scale {s:.3f}, OffsetZ {o:+.3f}")
                if new != y:
                    todo[n] = new
        if dry:
            return f"{pak.name}: {len(todo)} files would change\n" + "\n".join(notes)
        need_closed()
        keep = (keep_dir / mod_dir.name if keep_dir else pak.parent) / (pak.name + ".before_docstraxx")
        keep.parent.mkdir(parents=True, exist_ok=True)
        if not remove and not keep.exists():
            shutil.copy2(pak, keep)
        k = write_members(pak, todo, align=0) if todo else 0
        return f"{pak.name}: {k} files changed" + ("" if remove else f"; copy kept as {keep.name}") + "\n" + "\n".join(notes)
    raise Stop(f"No truck named {truck} in {mod_dir}.")


def source_xml(path: Path, mid: str, remove: bool, widths: dict[str, float]) -> str:
    x = path.read_text(encoding="utf-8")
    if remove:
        new = strip(x)
    else:
        need_class(x, path.stem)
        s, o, d = size(x, widths)
        new = add(x, s, o, mid)
    if new != x:
        tmp = path.with_name(path.name + ".writing"); tmp.write_text(new, encoding="utf-8"); os.replace(tmp, path)
    return f"{path.name}: " + ("line removed" if remove else f"Doc's TRAXX line added (Scale {s:.3f}, OffsetZ {o:+.3f})")


def plugin(paks: Path, remove: bool) -> str:
    b = bin_dir(paks)
    need_closed()
    hid = b / "hid.dll"
    if remove:
        for f in PLUGIN_FILES:
            (b / f).unlink(missing_ok=True)
        return f"plugin removed from {b}"
    if hid.exists() and b"TrackPlugin" not in hid.read_bytes():
        raise Stop(f"{hid} is another program's file; it was left alone.")
    for f in PLUGIN_FILES:
        src = DATA / "plugin" / f
        if not src.is_file():
            raise Stop(f"{src} is missing (build the plugin or use the release).")
        if f == "TrackPlugin.ini" and (b / f).exists():
            continue                                  # keep the player's own settings
        tmp = b / (f + ".writing"); shutil.copyfile(src, tmp); os.replace(tmp, b / f)
    return f"plugin installed in {b}"


def menu() -> int:
    """double-clicked exe: ask what to do"""
    print(f"Doc's TRAXX {VERSION} for Expeditions (PC). Close the game and the editor first.\n"
          "  1  install the track plugin + offer Doc's TRAXX on every stock scout\n"
          "  2  add Doc's TRAXX to a truck from a mod\n"
          "  3  remove Doc's TRAXX from the stock trucks + remove the plugin\n"
          "  4  remove Doc's TRAXX from a mod truck")
    c = input("Choose 1-4: ").strip()
    try:
        paks = find_game()
        if c == "1":
            print(vanilla(paks, mod_id(), False, True))
            if input("Write these changes? (y/n) ").strip().lower() == "y":
                print(plugin(paks, False)); print(vanilla(paks, mod_id(), False, False).splitlines()[-1])
        elif c in ("2", "4"):
            d = Path(input("The mod's folder (...\\.modio\\mods\\<id>): ").strip().strip('"'))
            ts = sorted({stem(n) for p in d.glob("*.pak") if p.name != "pc.pak"
                         for n in zipfile.ZipFile(p).namelist() if re.search(r"classes/trucks/[^/]+\.xml$", n)})
            print("Trucks: " + ", ".join(ts)); tr = input("Truck: ").strip()
            mid = None if c == "4" else mod_id()
            print(mod_truck(d, tr, mid, c == "4", True))
            if input("Write it? (y/n) ").strip().lower() == "y":
                print(mod_truck(d, tr, mid, c == "4", False))
        elif c == "3":
            print(vanilla(paks, None, True, False).splitlines()[-1]); print(plugin(paks, True))
    except Stop as e:
        print(f"Stopped: {e}")
    input("Press Enter to close.")
    return 0


def main(argv=None) -> int:
    if argv is None and len(sys.argv) == 1 and getattr(sys, "frozen", False):
        return menu()
    ap = argparse.ArgumentParser(description="Doc's TRAXX track units for Expeditions (PC)")
    ap.add_argument("--vanilla", action="store_true")
    ap.add_argument("--mod-dir"); ap.add_argument("--truck"); ap.add_argument("--xml")
    ap.add_argument("--plugin", action="store_true")
    ap.add_argument("--remove", action="store_true"); ap.add_argument("--plan", action="store_true")
    ap.add_argument("--game"); ap.add_argument("--mod-id")
    a = ap.parse_args(argv)
    try:
        if a.plugin:
            print(plugin(find_game(a.game), a.remove))
        elif a.vanilla:
            print(vanilla(find_game(a.game), None if a.remove else (a.mod_id or mod_id()), a.remove, a.plan))
        elif a.mod_dir and a.truck:
            print(mod_truck(Path(a.mod_dir), a.truck, None if a.remove else (a.mod_id or mod_id()), a.remove, a.plan))
        elif a.xml:
            if not a.remove and not a.mod_id:
                raise Stop("--xml needs --mod-id (the Doc's TRAXX mod.io id).")
            print(source_xml(Path(a.xml), a.mod_id, a.remove, {}))
        else:
            ap.print_help(); return 2
    except Stop as e:
        print(f"Stopped: {e}"); return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
