"""Wheel Options: more rims for the stock trucks of Expeditions: A MudRunner Game, under Rims, with the stock tyres.

Two kinds of rims:
  the game's own   put into the stock wheel sets they fit (catalog.json), between two marks
  ours             from the rim mod (rim_sets.json): the truck's stock set is swapped for the mod's copy of it + our rims
One file is changed, the game's initial.pak, and in it only wheel sets and the trucks our rims are for. Remove puts those
back as they were and leaves other tools' edits alone.

    wheel_options.py                 the window
    wheel_options.py --status | --apply | --remove   [--trucks a,b]   [--game <install folder>]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path

VERSION = "0.2.0"
BEGIN, END = "<!-- wheel options begin -->", "<!-- wheel options end -->"
PREFIX = "wopt_"                                  # every rim name this tool adds starts with it
DATA = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
MESH = re.compile(r'<TruckRim\b[^>]*?\bMesh="([^"]+)"')


class Stop(Exception):
    """a plain-language reason to stop"""


def stem(n: str) -> str:
    return n.replace("\\", "/").split("/")[-1].rsplit(".", 1)[0]


def catalog() -> dict:
    return json.loads((DATA / "catalog.json").read_text(encoding="utf-8"))


# ---- the game ---------------------------------------------------------------------------------------------------
def find_game(hint: str | None = None) -> Path:
    """the folder that holds initial.pak"""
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
            steam += [Path(p.replace("\\\\", "\\"))
                      for p in re.findall(r'"path"\s+"([^"]+)"', vdf.read_text("utf-8", "replace"))]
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
    raise Stop("Expeditions wasn't found. Choose the game's install folder.")


def running() -> list[str]:
    out = subprocess.run(["tasklist"], capture_output=True, text=True, creationflags=0x08000000).stdout.lower()
    return [n for n in ("Expeditions.exe", "ExpeditionsEditor.exe") if re.search(rf"^{n.lower()}\s", out, re.M)]


def need_closed() -> None:
    r = running()
    if r:
        raise Stop(f"Close {' and '.join(r)} first.")


def save_folders() -> list[Path]:
    home = Path(os.path.expanduser("~"))
    docs = {home / "Documents", home / "OneDrive/Documents"}
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            docs.add(Path(os.path.expandvars(winreg.QueryValueEx(k, "Personal")[0])))
    except OSError:
        pass
    return [d / "My Games/Expeditions/base/storage" for d in docs]


def fitted(names: set[str], folders=None) -> dict[str, list[str]]:
    """{save: the named rims it mentions}: a rim a save has fitted must not be taken out of the game"""
    out = {}
    for d in folders if folders is not None else save_folders():
        for f in d.rglob("CompleteSave*.dat") if d.is_dir() else ():
            b = f.read_bytes()
            hit = sorted(n for n in names if n.encode() in b)
            if hit:
                out[f.name] = hit
    return out


# ---- the wheel sets ---------------------------------------------------------------------------------------------
def sets_of(truck_xml: str) -> set[str]:
    truck_xml = re.sub(r"<!--.*?-->", "", truck_xml, flags=re.S)      # some lines are commented out
    return set(re.findall(r'<CompatibleWheels\b[^>]*?\bType="([^"]+)"', truck_xml))


def clean(xml: str) -> str:
    """the set without this tool's rims, byte for byte as it was before"""
    return re.sub(r"[ \t]*" + re.escape(BEGIN) + r".*?" + re.escape(END) + r"\r?\n", "", xml, flags=re.S)


def ours(xml: str) -> set[str]:
    return set(re.findall(r'Name="(' + PREFIX + r'[^"]+)"', xml))


def rim_name(r: dict) -> str:
    return PREFIX + stem(r["mesh"])


def add_rims(xml: str, rims: list[dict]) -> str:
    xml = clean(xml)
    if not rims:
        return xml
    j = xml.rfind("</TruckRims>")
    if j < 0 or xml.count("</TruckRims>") != 1:
        raise Stop("A wheel set isn't laid out as expected (no single list of rims).")
    nl = "\r\n" if "\r\n" in xml else "\n"
    k = xml.rfind("\n", 0, j) + 1
    if xml[k:j].strip():
        raise Stop("A wheel set isn't laid out as expected (the rim list's end shares its line).")
    lines = ["\t\t" + BEGIN]
    for r in rims:
        lines += [f'\t\t<TruckRim Mesh="{r["mesh"]}" Name="{rim_name(r)}">', "\t\t\t<GameData>",
                  f'\t\t\t\t<UiDesc UiDesc="{r["name"]}" UiName="{r["name"]}" />', "\t\t\t</GameData>", "\t\t</TruckRim>"]
    return xml[:k] + nl.join(lines + ["\t\t" + END]) + nl + xml[k:]


def read_game(pak: Path) -> tuple[dict, dict]:
    """-> ({set: (member, xml)}, {truck: its sets})"""
    sets, trucks = {}, {}
    with zipfile.ZipFile(pak) as z:
        for n in z.namelist():
            if re.search(r"classes/(wheels|trucks)/[^/]+\.xml$", n):
                x = z.read(n)
                if b"<TruckRims" in x and "/wheels/" in n:
                    sets[stem(n)] = (n, x.decode("utf-8"))
                elif b"<CompatibleWheels" in x:
                    trucks[stem(n)] = sets_of(x.decode("utf-8", "replace"))
    return sets, trucks


# ---- our own rims: a mod with one wheel set per truck; the truck's stock set is swapped for it ------------------
def rim_sets() -> dict:
    """{set: {"stock", "trucks", "rims"}}"""
    return json.loads((DATA / "rim_sets.json").read_text(encoding="utf-8"))


def rim_mod(folders=None) -> tuple[str, set] | None:
    """(mod id, the sets it holds) of the installed rim mod: the mod folder whose pak has our wheel sets"""
    best = None
    for d in folders if folders is not None else [s.parent / "Mods/.modio/mods" for s in save_folders()]:
        for f in d.glob("*/*.pak") if d.is_dir() else ():
            if f.name == "pc.pak" or not f.parent.name.isdigit():
                continue
            try:
                with zipfile.ZipFile(f) as z:
                    have = {stem(n) for n in z.namelist() if n.startswith("classes/wheels/")} & set(rim_sets())
            except (OSError, zipfile.BadZipFile):
                continue
            if have and (best is None or len(have) > len(best[1])):
                best = (f.parent.name, have)
    return best


def swapped(xml: str) -> dict[str, str]:
    """{our set as the truck names it (with its mod id): the stock set it stands for}"""
    return {m.group(0)[1:-1]: rim_sets()[m.group(1)]["stock"]
            for m in re.finditer(r'"(' + "|".join(rim_sets()) + r')_\d+"', xml)}


def swap(xml: str, truck: str, mod: tuple | None) -> str:
    """the truck file with our set in place of the stock one; no mod = the stock file"""
    for mine, stock in swapped(xml).items():
        xml = xml.replace(f'"{mine}"', f'"{stock}"')
    if mod:
        for c, s in rim_sets().items():
            if c in mod[1] and truck in s["trucks"]:
                if "DefaultWheelType=" not in xml or s["stock"] not in sets_of(xml):
                    raise Stop(f"{truck}: its file isn't laid out as expected, so it was left alone.")
                xml = re.sub(r'((?:DefaultWheelType|Type)=")' + s["stock"] + '"', rf'\g<1>{c}_{mod[0]}"', xml)
    return xml


def truck_files(pak: Path) -> dict:
    """{truck: (member, xml)} of the trucks our rims are made for"""
    want = {t for s in rim_sets().values() for t in s["trucks"]}
    with zipfile.ZipFile(pak) as z:
        return {stem(n): (n, z.read(n).decode("utf-8")) for n in z.namelist()
                if re.search(r"classes/trucks/[^/]+\.xml$", n) and stem(n) in want}


def plan(sets: dict, trucks: dict, cat: dict, chosen: set | None = None) -> dict:
    """{set: [rims to add]}. A set several trucks share takes a rim only if it suits ALL of them; with a choice of
    trucks, a set is changed only if one of the chosen trucks uses it."""
    out = {}
    for c, rims in cat.items():
        users = {t for t, s in trucks.items() if c in s}
        if c not in sets or not users or (chosen is not None and not users & chosen):
            continue
        have = set(MESH.findall(clean(sets[c][1])))
        # the model must still be one the game itself uses
        out[c] = [r for r in rims if users <= set(r["trucks"]) and r["mesh"] not in have
                  and r["from"] in sets and f'"{r["mesh"]}"' in clean(sets[r["from"]][1])]
    return {c: r for c, r in out.items() if r}


# ---- writing initial.pak ----------------------------------------------------------------------------------------
def splice(data: bytearray, member: str, payload: bytes) -> bytearray:
    """replace one member's bytes and fix only the sizes and offsets that forces; every other byte stays the file's own
    (a pak rebuilt by a zip library is one the game may refuse)"""
    i = data.rfind(b"PK\5\6")
    n, _, cd = struct.unpack("<HII", data[i + 10:i + 20])
    p, rows = cd, []
    for _ in range(n):
        if data[p:p + 4] != b"PK\1\2":
            raise Stop("The game file's index isn't laid out as expected.")
        meth, = struct.unpack_from("<H", data, p + 10)
        csz, = struct.unpack_from("<I", data, p + 20)
        nl, el, cl = struct.unpack_from("<HHH", data, p + 28)
        lho, = struct.unpack_from("<I", data, p + 42)
        rows.append((p, bytes(data[p + 46:p + 46 + nl]).decode("utf-8", "replace").replace("\\", "/"), meth, csz, lho))
        p += 46 + nl + el + cl
    hit = [r for r in rows if r[1] == member]
    if len(hit) != 1 or hit[0][2] not in (0, 8):
        raise Stop(f"{member}: not found once in the game file.")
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
        raise Stop("The game file isn't laid out as expected.")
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


def write_sets(pak: Path, new: dict[str, str]) -> int:
    """{member: xml} into the pak: made and checked in a copy, then swapped in. -> how many members changed"""
    with zipfile.ZipFile(pak) as z:
        before = {i.filename: i.CRC for i in z.infolist()}
        todo = {m: x.encode("utf-8") for m, x in new.items()}
        todo = {m: x for m, x in todo.items() if z.read(m) != x}
    if not todo:
        return 0
    if shutil.disk_usage(pak.parent).free < pak.stat().st_size + 50_000_000:
        raise Stop("There isn't enough free space on the game's drive to make a checked copy.")
    stamp = pak.stat().st_mtime_ns
    data = bytearray(pak.read_bytes())
    for m, x in todo.items():
        data = splice(data, m, x)
    i = data.rfind(b"PK\5\6")
    data = data[:i + 22 + struct.unpack_from("<H", data, i + 20)[0]]
    data += b"\0" * (-len(data) % 4096)
    tmp = pak.with_name(pak.name + ".wheeloptions_tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        with zipfile.ZipFile(tmp) as z:
            after = {k.filename: k.CRC for k in z.infolist()}
            ok = z.testzip() is None and all(z.read(m) == x for m, x in todo.items())
        others = {k: v for k, v in before.items() if k not in todo} == {k: v for k, v in after.items() if k not in todo}
        if not ok or not others:
            raise Stop("The new game file failed its check, so nothing was changed.")
        if pak.stat().st_mtime_ns != stamp or running():
            raise Stop("The game was started or its file changed meanwhile, so nothing was changed.")
        os.replace(tmp, pak)
    finally:
        tmp.unlink(missing_ok=True)
    return len(todo)


# ---- what the buttons do ----------------------------------------------------------------------------------------
def status(paks: Path) -> dict:
    """{truck: (stock rims, rims added now, rims it can add)}, ours and the game's together"""
    pak = paks / "initial.pak"
    sets, trucks = read_game(pak)
    mod, files = rim_mod(), truck_files(pak)
    p = plan(sets, trucks, catalog())
    out = {}
    for t, ss in sorted(trucks.items()):
        mine = {c for c, s in rim_sets().items() if t in s["trucks"]}
        if not any(c in p for c in ss) and not mine:
            continue
        x = files[t][1] if t in files else ""
        on = swapped(x)
        now, added, could = set(), set(), set()
        for c in {on.get(c, c) for c in ss} & set(sets):
            stock = clean(sets[c][1])
            now |= {m for m in MESH.findall(stock) if "material_test" not in m}
            if c in ss:
                added |= set(MESH.findall(sets[c][1])) - set(MESH.findall(stock))
                could |= {r["mesh"] for r in p.get(c, [])}
        ours_n = sum(rim_sets()[c]["rims"] for c in mine)
        have = bool(mod) and mine <= mod[1]
        live = bool(mod) and any(k.endswith("_" + mod[0]) for k in on)
        out[t] = (len(now), len(added - now) + (ours_n if live else 0), len(could - now) + (ours_n if have else 0))
    return out


def notice(paks: Path) -> str:
    mod, files = rim_mod(), truck_files(paks / "initial.pak")
    lost = [t for t, (_, x) in files.items() if any(not mod or not k.endswith("_" + mod[0]) for k in swapped(x))]
    if lost:
        return ("The rim mod isn't installed any more, but these trucks still use it: " + ", ".join(lost)
                + ". Install the mod again, or press Remove all before you start the game.")
    return "" if mod else "Our own rims aren't listed because the rim mod isn't installed."


def change(paks: Path, p: dict, put: dict) -> int:
    """make the game hold exactly the plan's rims, and the trucks as given in put {truck: xml}"""
    need_closed()
    pak = paks / "initial.pak"
    sets, _ = read_game(pak)
    was = set().union(*(ours(x) for _, x in sets.values()))
    will = {rim_name(r) for rims in p.values() for r in rims}
    files, mod = truck_files(pak), rim_mod()
    was_sets = {k for _, x in files.values() for k in swapped(x)}
    will_sets = {k for x in put.values() for k in swapped(x)} | {k for t, (_, x) in files.items() if t not in put for k in swapped(x)}
    # a set of a mod that is gone can't be kept, fitted or not
    kept = {k for k in was_sets - will_sets if mod and k.endswith("_" + mod[0])}
    hit = fitted((was - will) | kept)
    if hit:
        raise Stop("A save still has one of the added rims or wheel sets on a truck (" + "; ".join(hit) + "). "
                   "Fit stock wheels on it in the garage, save, and try again.")
    new = {m: add_rims(x, p.get(c, [])) for c, (m, x) in sets.items() if c in p or BEGIN in x}
    new.update({files[t][0]: x for t, x in put.items()})
    return write_sets(pak, new)


def apply(paks: Path, chosen: set | None = None) -> str:
    pak = paks / "initial.pak"
    sets, trucks = read_game(pak)
    mod, files = rim_mod(), truck_files(pak)
    put = {t: swap(x, t, mod if chosen is None or t in chosen else None) for t, (_, x) in files.items()}
    after = {t: sets_of(put[t]) if t in put else s for t, s in trucks.items()}
    p = plan(sets, after, catalog(), chosen)
    n = change(paks, p, put)
    if not n:
        return "Already in the game. Nothing to change."
    ours_on = [t for t, x in put.items() if swapped(x)]
    return (f"{sum(map(len, p.values()))} of the game's rims added to {len(p)} wheel sets; our own rims on "
            f"{len(ours_on)} trucks.")


def remove(paks: Path) -> str:
    files = truck_files(paks / "initial.pak")
    n = change(paks, {}, {t: swap(x, t, None) for t, (_, x) in files.items()})
    return f"{n} game files put back as they were." if n else "None of this tool's rims are in the game."


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    for f in ("--status", "--apply", "--remove"):
        ap.add_argument(f, action="store_true")
    ap.add_argument("--trucks")
    ap.add_argument("--game")
    a = ap.parse_args(argv)
    if not (a.status or a.apply or a.remove):
        import window
        return window.main()
    try:
        paks = find_game(a.game)
        if a.apply:
            print(apply(paks, set(a.trucks.split(",")) if a.trucks else None))
        elif a.remove:
            print(remove(paks))
        else:
            for t, (now, added, could) in status(paks).items():
                print(f"{t:36} {now:2} stock, {added:2} added, {could:2} available")
            print(notice(paks))
    except Stop as e:
        print(e)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
