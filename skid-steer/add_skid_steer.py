"""Give a truck from a mod a "Skid Steer" garage option in Expeditions: A MudRunner Game (PC), and install the plugin
that drives it.

    python add_skid_steer.py                                         asks step by step (double-click friendly)
    python add_skid_steer.py --plugin                                install the skid steer plugin into the game
    python add_skid_steer.py --plugin --remove                       take the plugin out again
    python add_skid_steer.py --mod-dir "<mods folder>\\<id>" --truck their_truck --plan
    python add_skid_steer.py --mod-dir "<mods folder>\\<id>" --truck their_truck
    python add_skid_steer.py --mod-dir "<mods folder>\\<id>" --truck their_truck --remove

  --plan     say what would change, change nothing
  --remove   take out only what this tool added (the set and its truck copy, or the plugin)

WHAT IT DOES TO A TRUCK
  1. Finds the truck class and the suspension file it uses, both inside that mod's own paks.
  2. Writes classes/truck_replacements/<truck>_skid.xml: a copy of the truck with every wheel locked straight
     (SteeringAngle 0) and every wheel always driven (Torque "default" = full-time 4x4). Nothing else changes:
     handbrake, tires, engine and add-ons stay as the author made them.
  3. Adds one suspension set, "Skid Steer", to the truck's suspension file: a copy of its default set that swaps in
     that truck copy (TruckReplacement, the game's own way of changing a truck per suspension). The truck's own
     sets and its normal steering stay; you pick Skid Steer in the garage like any suspension.
  One backup of each pak it changes is kept (*.skid_bak).

WHAT THE PLUGIN DOES
  version.dll + SherpSkid.ini go next to Expeditions.exe (Sources\\Bin). The game loads it at start. While you drive
  a truck whose wheels cannot steer, steering pushes the wheels on one side forward and the other side back, so the
  truck turns on the spot. Let go and the push stops. It checks the game's code before it changes anything and does
  nothing on a game build it does not know. Keys while driving: F9 on/off, F10 stronger, F11 weaker, F8 flip
  direction. Settings: SherpSkid.ini. Without the plugin, a Skid Steer truck drives straight and cannot turn.

LIMITS
  - PC only (the plugin is a Windows DLL). The game's final build 1.847841 only; any other build: the plugin stays off.
  - Trucks from mods only: a truck that came with the game keeps its files in the game's own paks, which this tool
    does not change. A mod truck whose suspension file lives in the game or in another mod is refused for the same
    reason.
  - Steering input is read from the keyboard (A/D, arrow keys) and an Xbox-style gamepad's left stick. A racing
    wheel or rebound keys are not seen.

SHARING: changing a truck on your own PC is yours to do. Uploading someone else's truck with this added needs their
permission or their license. A mod.io update of that truck replaces its paks: run this again afterwards.

Needs: Python 3.10+ (or the .exe). Close the game while it runs.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
sys.path.insert(0, str(HERE))
from saber import gamepaths  # noqa: E402

VERSION = "1.0.0"
MARK = "<!-- Skid Steer (add_skid_steer.py) -->"
BAK = ".skid_bak"
SET_TAIL = "_skid"
UI_NAME = "Skid Steer"
UI_DESC = ("Locks every wheel straight and drives them all. Steer and the wheels on one side drive against the "
           "other, so the truck turns on the spot. Needs the Skid Steer plugin.")
PRICE = "6000"
PLUGIN_TAG = b"SherpSkid"                    # a version.dll without this is someone else's: never touched


# ---------------------------------------------------------------- truck xml
def wheel_tags(xml: str) -> list[re.Match]:
    """the truck's own <Wheel .../> entries: inside <Wheels> blocks only (a <Wheel> under <_templates> is a template)"""
    out = []
    for blk in re.finditer(r"<Wheels\b[^>]*>(.*?)</Wheels>", xml, flags=re.S):
        out += [m for m in re.finditer(r"<Wheel\b[^>]*?/?>", xml[:blk.end()]) if m.start() >= blk.start(1)]
    return out


def set_attr(tag: str, name: str, value: str) -> str:
    if re.search(rf'\b{name}="[^"]*"', tag):
        return re.sub(rf'\b{name}="[^"]*"', f'{name}="{value}"', tag, count=1)
    head = re.match(r"<Wheel\b", tag).end()
    return tag[:head] + f' {name}="{value}"' + tag[head:]


def skid_truck(xml: str) -> str:
    """the truck with every wheel straight (SteeringAngle 0) and always driven (Torque "default")."""
    tags = wheel_tags(xml)
    if len(tags) < 4:
        raise SystemExit(f"found {len(tags)} <Wheel> entries in the truck, need at least 4 (two each side)")
    out, last = [], 0
    for m in tags:
        t = set_attr(set_attr(m.group(0), "SteeringAngle", "0"), "Torque", "default")
        out += [xml[last:m.start()], t]
        last = m.end()
    out.append(xml[last:])
    # Torque: measured 12-17 on the Axolotl, "default" wheels get engine torque in 2WD and AWD, "full" wheels only
    # with AWD engaged; an all-"full" truck never moved in 2WD. The handbrake stays: without it the idle truck rolls.
    return MARK + "\n" + "".join(out)


def susp_socket(xml: str) -> tuple[str, str]:
    m = re.search(r"<SuspensionSocket\b[^>]*>", xml)
    if not m:
        raise SystemExit("the truck has no <SuspensionSocket>: nothing to add a garage option to")
    t = re.search(r'\bType="([^"]+)"', m.group(0))
    d = re.search(r'\bDefault="([^"]+)"', m.group(0))
    if not t or not d:
        raise SystemExit("the truck's <SuspensionSocket> has no Type or Default")
    return t.group(1), d.group(1)


def set_block(susp: str, name: str) -> re.Match | None:
    return re.search(r'([ \t]*<SuspensionSet\b(?:(?!</SuspensionSet>).)*?\bName="%s".*?</SuspensionSet>)' % re.escape(name),
                     susp, flags=re.S)


def add_set(susp: str, default: str, rep: str) -> str:
    m = set_block(susp, default)
    if not m:
        raise SystemExit(f"the suspension file has no set named {default}")
    b = m.group(1)
    b = re.sub(r'\s+TruckReplacement="[^"]*"', "", b)
    b = b.replace(f'Name="{default}"', f'Name="{default}{SET_TAIL}"\n\t\tTruckReplacement="{rep}"', 1)
    for attr, val in (("UiName", UI_NAME), ("UiDesc", UI_DESC), ("Price", PRICE)):
        b, k = re.subn(rf'\b{attr}="[^"]*"', f'{attr}="{val}"', b)     # some sets carry UiName twice: all of them
        if k < 1:
            raise SystemExit(f"the default suspension set has no {attr} to change: add the set by hand")
    i = susp.rindex("</SuspensionSetVariants>")
    return susp[:i] + "\t" + MARK + "\n" + b.strip("\n") + "\n" + susp[i:]


def remove_set(susp: str, default: str) -> str:
    m = set_block(susp, default + SET_TAIL)
    if not m:
        return susp
    head = susp[:m.start()]
    k = head.rfind(MARK)
    if k >= 0 and not head[k + len(MARK):].strip():      # the marker line this tool put right before the set
        head = head[:head.rfind("\n", 0, k) + 1]
    return head + susp[m.end():].lstrip("\n")


# ---------------------------------------------------------------- mod paks
def find_member(names: list[str], tail: str) -> str | None:
    hits = [n for n in names if n == tail or n.endswith("/" + tail)]
    return hits[0] if hits else None


def mods_root() -> Path:
    return gamepaths.media_root().parent / "base" / "Mods" / ".modio" / "mods"


def trucks_in(mod: Path) -> list[str]:
    out = []
    for p in mod.glob("*.pak"):
        if p.name.lower() == "pc.pak":
            continue
        with zipfile.ZipFile(p) as z:
            for n in z.namelist():
                m = re.search(r"classes/trucks/([^/]+)\.xml$", n)
                if m:
                    head = z.read(n)[:6000]
                    if b"<Truck" in head and b"<TruckAddon" not in head:
                        out.append(m.group(1))
    return sorted(set(out))


def rewrite(pak: Path, put: dict[str, bytes], drop: set[str]) -> None:
    """copy the pak with members replaced/added/removed (DEFLATE, like every mod pak); swap in at the end"""
    tmp = pak.with_name(pak.name + ".skid_tmp")
    with zipfile.ZipFile(pak) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            if info.filename in put or info.filename in drop:
                continue
            dst.writestr(info.filename, src.read(info), compress_type=info.compress_type)
        for n, b in put.items():
            dst.writestr(n, b, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(tmp) as z:
        if z.testzip() is not None or any(z.read(n) != b for n, b in put.items()) or any(n in z.namelist() for n in drop):
            tmp.unlink()
            raise SystemExit(f"{pak.name} did not read back -- nothing changed")
    os.replace(tmp, pak)


def game_running() -> bool:
    out = subprocess.run(["tasklist"], capture_output=True, text=True, creationflags=0x08000000).stdout
    return bool(re.search(r"^Expeditions\.exe\s", out, re.M | re.I))


def locate(mod: Path, truck: str) -> dict:
    paks = [p for p in sorted(mod.glob("*.pak")) if p.name.lower() != "pc.pak"]
    found = {}
    for p in paks:
        names = zipfile.ZipFile(p).namelist()
        c = find_member(names, f"classes/trucks/{truck}.xml")
        if c:
            found = {"pak": p, "cls": c, "names": names}
            break
    if not found:
        raise SystemExit(f"no classes/trucks/{truck}.xml in any pak in {mod}")
    with zipfile.ZipFile(found["pak"]) as z:
        xml = z.read(found["cls"]).decode("utf-8-sig")
    stype, default = susp_socket(xml)
    sk = find_member(found["names"], f"classes/suspensions/{stype}.xml")
    if not sk:
        raise SystemExit(f"{truck} uses the suspension file {stype}, which is not in this mod's pak (it comes from the "
                         "game or another mod). This tool only changes the mod's own files, so it stops here.")
    root = found["cls"][:found["cls"].index("classes/trucks/")]
    with zipfile.ZipFile(found["pak"]) as z:
        susp = z.read(sk).decode("utf-8-sig")
    base_xml = xml
    m = set_block(susp, default)
    if m and (r := re.search(r'\bTruckReplacement="([^"]+)"', m.group(1))):
        rp = find_member(found["names"], f"classes/truck_replacements/{r.group(1)}.xml")
        if not rp:
            raise SystemExit(f"the default suspension already swaps in {r.group(1)}, which is not in this mod's pak")
        with zipfile.ZipFile(found["pak"]) as z:
            base_xml = z.read(rp).decode("utf-8-sig")
    rep = f"{truck}{SET_TAIL}"
    return dict(found, xml=xml, susp=susp, sk=sk, default=default, base_xml=base_xml, rep=rep,
                rep_member=f"{root}classes/truck_replacements/{rep}.xml")


def run(a) -> None:
    mod = Path(a.mod_dir)
    L = locate(mod, a.truck)
    pak = L["pak"]
    if not a.plan and game_running():
        raise SystemExit("Expeditions is running: close the game first")
    has = set_block(L["susp"], L["default"] + SET_TAIL) is not None
    if a.remove:
        if not has and L["rep_member"] not in L["names"]:
            raise SystemExit(f"{a.truck} has no Skid Steer set from this tool: nothing to remove")
        if a.plan:
            print(f"would remove the Skid Steer set and {L['rep_member']} from {pak.name}")
            return
        rewrite(pak, {L["sk"]: remove_set(L["susp"], L["default"]).encode("utf-8")}, {L["rep_member"]})
        print(f"removed Skid Steer from {a.truck} in {pak.name}")
        return
    if has:
        raise SystemExit(f"{a.truck} already has a Skid Steer set (run with --remove first to redo it)")
    rep_xml = skid_truck(L["base_xml"])
    susp = add_set(L["susp"], L["default"], L["rep"])
    n = len(wheel_tags(L["base_xml"]))
    print(f"{a.truck} in {pak.name}:")
    print(f"  truck copy  {L['rep_member']}  ({n} wheels: straight, all driven)")
    print(f"  garage set  \"{UI_NAME}\" in {L['sk']}  (copy of {L['default']})")
    if a.plan:
        print("  --plan: nothing changed")
        return
    bak = pak.with_name(pak.name + BAK)
    if not bak.exists():
        shutil.copy2(pak, bak)
    rewrite(pak, {L["rep_member"]: rep_xml.encode("utf-8"), L["sk"]: susp.encode("utf-8")}, set())
    print(f"done (backup {bak.name}). Install the plugin too (--plugin), start the game, open {a.truck} in the "
          "garage and pick Skid Steer under Suspension.")


# ---------------------------------------------------------------- plugin
def bin_dir() -> Path:
    g = gamepaths.game_dir("expeditions")
    if not g or not (g / "Sources" / "Bin").is_dir():
        raise SystemExit("Expeditions' install folder not found: set SABER_GAME_DIR to the folder that holds Sources")
    return g / "Sources" / "Bin"


def plugin(a) -> None:
    b = bin_dir()
    dll, ini = b / "version.dll", b / "SherpSkid.ini"
    if game_running():
        raise SystemExit("Expeditions is running: close the game first")
    if dll.exists() and PLUGIN_TAG not in dll.read_bytes():
        raise SystemExit(f"{dll} is not the skid steer plugin (another mod or tool put it there): not touched")
    if a.remove:
        for f in (dll, ini, b / "SherpSkid.log"):
            f.unlink(missing_ok=True)
        print(f"skid steer plugin removed from {b}")
        return
    src = HERE / "plugin"
    built = next((p for p in (src / "version.dll", src / "build" / "version.dll") if p.is_file()), None)
    if not built or not (src / "SherpSkid.ini").is_file():
        raise SystemExit(f"the built plugin is not in {src}: use the release download, or build it (plugin/build.bat)")
    shutil.copy2(built, dll)
    if not ini.exists():                          # keep the player's own settings on a reinstall
        shutil.copy2(src / "SherpSkid.ini", ini)
    if hashlib.sha256(dll.read_bytes()).digest() != hashlib.sha256(built.read_bytes()).digest():
        raise SystemExit("version.dll did not copy cleanly")
    print(f"skid steer plugin installed in {b} (version.dll, SherpSkid.ini). The game log is SherpSkid.log there.")


# ---------------------------------------------------------------- step by step
def ask(prompt: str, options: list[str]) -> str:
    for i, o in enumerate(options, 1):
        print(f"  {i:2d}. {o}")
    while True:
        v = input(f"{prompt} (number, or Enter to quit): ").strip()
        if not v:
            raise SystemExit("nothing changed")
        if v.isdigit() and 1 <= int(v) <= len(options):
            return options[int(v) - 1]


def interactive(a) -> None:
    print(f"Skid Steer for Expeditions {VERSION}\n")
    what = ask("What do you want to do?", ["add Skid Steer to a truck mod", "remove Skid Steer from a truck mod",
                                           "install the skid steer plugin", "remove the skid steer plugin"])
    if "plugin" in what:
        a.remove = what.startswith("remove")
        plugin(a)
        return
    mods = mods_root()
    dirs = [d for d in sorted(mods.glob("*")) if d.is_dir() and trucks_in(d)] if mods.is_dir() else []
    if not dirs:
        raise SystemExit(f"no truck mods found in {mods}; run with --mod-dir <folder>")
    label = {f"{d.name}  ({', '.join(trucks_in(d))})": d for d in dirs}
    a.mod_dir = str(label[ask("Which mod?", list(label))])
    names = trucks_in(Path(a.mod_dir))
    a.truck = names[0] if len(names) == 1 else ask("Which truck?", names)
    a.remove = what.startswith("remove")
    a.plan = True
    run(a)
    if input("\nGo ahead? (y/N): ").strip().lower() != "y":
        raise SystemExit("nothing changed")
    a.plan = False
    run(a)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Skid Steer garage option + plugin for truck mods (Expeditions, PC)")
    ap.add_argument("--mod-dir", help="the truck mod's folder in ...\\Mods\\.modio\\mods\\<id>")
    ap.add_argument("--truck", help="the truck class name (classes/trucks/<name>.xml)")
    ap.add_argument("--plugin", action="store_true", help="install (or with --remove, remove) the plugin")
    ap.add_argument("--plan", action="store_true", help="say what would change, change nothing")
    ap.add_argument("--remove", action="store_true", help="take out what this tool added")
    a = ap.parse_args(argv)
    try:
        if a.plugin:
            plugin(a)
        elif a.mod_dir and a.truck:
            run(a)
        elif a.mod_dir or a.truck:
            ap.error("give both --mod-dir and --truck")
        else:
            interactive(a)
    except SystemExit as e:
        if e.code not in (None, 0):
            print(e.code if isinstance(e.code, str) else "stopped")
        if getattr(sys, "frozen", False):
            input("\nPress Enter to close.")
        return 0 if e.code in (None, 0) else 1
    if getattr(sys, "frozen", False):
        input("\nPress Enter to close.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
