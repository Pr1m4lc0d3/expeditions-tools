"""Hang D's Nutz off a truck mod in Expeditions: A MudRunner Game (PC).

D's Nutz ships for the 39 vanilla trucks (mod.io: Doc's Rocks D's Nutz). This tool gives a truck from a MOD the same
eight pairs, hung from that truck's own rear hitch:

    python add_ds_nutz.py                                    asks step by step (double-click friendly)
    python add_ds_nutz.py --mod-dir "<mods folder>\\<id>" --truck their_truck --plan
    python add_ds_nutz.py --mod-dir "<mods folder>\\<id>" --truck their_truck
    python add_ds_nutz.py --mod-dir "<mods folder>\\<id>" --truck their_truck --remove

  --plan            measure the hitch and save a picture of it, change nothing
  --nudge DX DY DZ  move the hang point by this much (meters; x forward, y up, z left) when the picture says so
  --at X Y Z        use exactly this hang point (truck model space, meters)
  --remove          take D's Nutz out again (only what this tool added)

WHAT IT DOES
  1. Finds the D's Nutz you installed from mod.io (it copies the eight pairs from there, so install that first).
  2. Reads the truck class and its converted mesh from the truck mod, and measures the rear hitch: upward rays
     along the truck's centerline find the lowest solid underside near the back, and the shackle pin goes
     20.5 mm under it. A side-and-rear picture of the result is saved so a person can look before anything changes.
  3. Adds one empty hitch slot, DsNuts<Truck>M<mod id>, to the truck class, and puts the eight pairs (classes,
     meshes, textures) into that mod's own paks, after one backup of each pak (*.dsnutz_bak).

The pairs keep their perks: Chrome gearbox, Candy Red engine, Hunter Orange fuel tank, Gunmetal suspension (-20 %),
Olive Drab fuel, Desert Tan repair points, Polished Brass wheel repairs, Rainbow all four damage types (-10 %).

SHARING: changing a truck on your own PC is yours to do. Uploading someone else's truck with D's Nutz added needs
their permission or their license. A mod.io update of that truck replaces its paks: run this again afterwards.

Needs: Python 3.10+, numpy, Pillow. No Blender or editor: the meshes and textures come ready-made from D's Nutz.
Close the game while it runs.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np

HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
sys.path.insert(0, str(HERE))
from saber import gamepaths  # noqa: E402
from saber.stock_mesh import frame_blocks  # noqa: E402

VERSION = "1.0.0"
MARK = "<!-- D's Nutz (add_ds_nutz.py) -->"
OTHER_MARKS = ("<!-- D's Nutz integration v2 -->", "<!-- D's Nuts hitch socket (dsnuts.py) -->")
RELEASE_ID = 6570621                      # mod.io "Doc's Rocks D's Nutz"
BAK = ".dsnutz_bak"
PIN_DROP = 0.0205                         # shackle pin center under the surface the tab is welded to
HANG = 0.224                              # pin -> bottom of the pair, hanging straight
# frames that are not the truck's own steel under the rear (glass, cab interiors, wheels, suspension, racks)
SKIP_FRAMES = ("glass", "mirror", "cockpit", "windshield", "gauge", "guges", "lp_cab", "hp_cab", "dash", "driveline",
               "wheel", "rack", "steering", "interior", "suspension", "shock", "spring", "axle")


# ---------------------------------------------------------------- names
def camel(name: str) -> str:
    return "".join(p[:1].upper() + p[1:] for p in re.split(r"[_\-\s]+", name) if p)


def socket(truck: str, mod_id: str) -> str:
    # the mod id keeps a mod truck that shares a vanilla truck's name from also listing the vanilla pairs
    return f"DsNuts{camel(truck)}M{mod_id}"


def f3(v) -> str:
    return "(" + "; ".join(f"{x:.4f}".rstrip("0").rstrip(".") if abs(x) > 1e-9 else "0" for x in v) + ")"


# ---------------------------------------------------------------- the D's Nutz release (source of the pairs)
def mods_root() -> Path:
    return gamepaths.media_root().parent / "base" / "Mods" / ".modio" / "mods"


def find_release(mods: Path) -> Path:
    """the installed D's Nutz mod: its folder holds ds_nuts.pak with the vanilla Don 71 pairs"""
    cands = [mods / str(RELEASE_ID)] + [d for d in sorted(mods.glob("*")) if d.is_dir()]
    for d in cands:
        p = d / "ds_nuts.pak"
        if p.is_file() and (d / "pc.pak").is_file():
            with zipfile.ZipFile(p) as z:
                if any(n.endswith("/don_71_ds_nuts_chrome.xml") for n in z.namelist()):
                    return d
    raise SystemExit("D's Nutz is not installed. Get 'Doc's Rocks D's Nutz' from mod.io, run its setup, then run "
                     "this again (this tool copies the eight pairs from it).")


def release_parts(rel: Path) -> tuple[dict[str, str], dict[str, bytes], dict[str, bytes]]:
    """({color key: class xml template}, {mesh member: bytes}, {texture member: bytes})"""
    with zipfile.ZipFile(rel / "ds_nuts.pak") as z:
        tpl = {}
        for n in z.namelist():
            m = re.search(r"/don_71_ds_nuts_([a-z]+)\.xml$", n)
            if m:
                tpl[m.group(1)] = z.read(n).decode("utf-8-sig")
        meshes = {n: z.read(n) for n in z.namelist() if n.startswith("prebuild/meshes/trucks_ds_nutz_")}
    with zipfile.ZipFile(rel / "pc.pak") as z:
        tex = {n: z.read(n) for n in z.namelist() if "/trucks_ds_nutz_" in n}
    if len(tpl) < 8 or len(meshes) < 8 or not tex:
        raise SystemExit(f"the D's Nutz install in {rel} looks incomplete ({len(tpl)} pairs, {len(meshes)} meshes, "
                         f"{len(tex)} textures): reinstall it")
    return tpl, meshes, tex


def pair_xml(template: str, sock: str) -> str:
    out, n = re.subn(r'<InstallSocket Type="[^"]+"', f'<InstallSocket Type="{sock}"', template)
    if n != 1:
        raise SystemExit("unexpected D's Nutz class layout (InstallSocket)")
    return out


# ---------------------------------------------------------------- the truck mod
def find_member(names: list[str], tail: str) -> str | None:
    hits = [n for n in names if n == tail or n.endswith("/" + tail)]
    return hits[0] if hits else None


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


def truck_mesh_ref(xml: str) -> str:
    m = re.search(r'<PhysicsModel[^>]*Mesh="([^"]+)"', xml) or re.search(r'Mesh="([^"]+)"', xml)
    if not m:
        raise SystemExit("the truck class has no PhysicsModel Mesh=...")
    return m.group(1)


def mesh_blob(ref: str, paks: list[Path]) -> bytes:
    member = "prebuild/meshes/" + ref.replace("/", "_")
    for p in paks:
        if p.is_file():
            with zipfile.ZipFile(p) as z:
                m = find_member(z.namelist(), member)
                if m:
                    return z.read(m)
    gd = gamepaths.game_dir()
    sh = Path(gd) / "preload" / "paks" / "client" / "shared.pak" if gd else None
    if sh and sh.is_file():
        with zipfile.ZipFile(sh) as z:
            if "[meshes]/" + ref.replace("/", "_") in z.namelist():     # a mod on a vanilla body
                return z.read("[meshes]/" + ref.replace("/", "_"))
    raise SystemExit(f"the truck's converted mesh ({ref}) is not in the mod or the game")


def parent_frame(blob: bytes, xml: str) -> str | None:
    """the chassis frame the slot hangs from (what it moves with); None = the truck's root"""
    for f in ("BoneChassis_cdt", "ChassisBone_cdt"):
        if (b"\x00" + f.encode() + b"\x00") in blob:
            return f
    return None


# ---------------------------------------------------------------- measuring the hitch
def body_tris(blob: bytes) -> np.ndarray:
    T = []
    for name, bl in frame_blocks(blob).items():
        if any(k in name.lower() for k in SKIP_FRAMES):
            continue
        pts = [bb.positions for bb in bl if len(bb.positions)]
        if pts:
            P = np.concatenate(pts)
            if P[:, 1].min() < -0.05 and (P.max(0) - P.min(0)).max() < 1.0:
                continue                     # a small part stored in its own local space (sits round the origin)
        for b in bl:
            f = b.faces[(b.faces[:, 0] != b.faces[:, 1]) & (b.faces[:, 1] != b.faces[:, 2])]
            T.append(b.positions[f])
    if not T:
        raise SystemExit("no structural geometry found in the truck mesh")
    return np.concatenate(T).astype(float)


def ground_y(xml: str) -> float | None:
    """the ground under the truck: lowest wheel center minus the wheel radius (wheel class radius 1 x Scale)"""
    W = wheels(xml)
    m = re.search(r'<CompatibleWheels[^>]*Scale="([\d.]+)"', xml)
    return min(w[1] for w in W) - float(m.group(1)) if W and m else None


def chassis_offset(blob: bytes) -> np.ndarray | None:
    """placement of the truck's chassis bone (BoneChassis_cdt / ChassisBone_cdt) in the mesh, if it has one"""
    import struct
    g = blob[4 + struct.unpack_from("<I", blob, 0)[0]:]
    for name in (b"BoneChassis_cdt", b"ChassisBone_cdt"):
        for m in re.finditer(rb"\x00(" + name + rb")\x00", g):
            o = m.start() + 1
            if struct.unpack_from("<I", g, o - 4)[0] != len(name) + 1:
                continue
            M = np.array(struct.unpack_from("<16f", g, o + len(name) + 1)).reshape(4, 4)
            if np.isfinite(M).all() and abs(M[3, 3] - 1) < 1e-3:
                return M[3, :3].copy()
    return None


def placed_tris(blob: bytes, xml: str) -> np.ndarray:
    """the truck's steel where the game draws it. Some builders skin the whole body to the chassis bone, so the mesh
    stores it relative to that bone (12-03: the truck-builder trucks sit exactly 1 m low). Test: if the steel reaches
    far below the ground the truck's own wheels stand on, add the chassis bone's placement."""
    T = body_tris(blob)
    g = ground_y(xml)
    off = chassis_offset(blob)
    if g is not None and off is not None and np.abs(off).max() > 1e-4:
        if float(T[:, :, 1].min()) < g - 0.15 and float((T[:, :, 1] + off[1]).min()) >= g - 0.15:
            T = T + off
    return T


def up_hits(tris: np.ndarray, x: float, z: float) -> float | None:
    """height of the lowest surface straight above (x, z), seen from below"""
    a = tris[:, 0]; u = tris[:, 1] - a; v = tris[:, 2] - a
    den = u[:, 0] * v[:, 2] - u[:, 2] * v[:, 0]
    with np.errstate(divide="ignore", invalid="ignore"):
        b = ((x - a[:, 0]) * v[:, 2] - (z - a[:, 2]) * v[:, 0]) / den
        c = (u[:, 0] * (z - a[:, 2]) - u[:, 2] * (x - a[:, 0])) / den
        y = a[:, 1] + b * u[:, 1] + c * v[:, 1]
    ok = (np.abs(den) > 1e-9) & (b >= -1e-6) & (c >= -1e-6) & (b + c <= 1.000001)
    return float(y[ok].min()) if ok.any() else None


def wheels(xml: str) -> list[tuple[float, float, float]]:
    return [tuple(float(v) for v in m.group(1).split(";"))
            for m in re.finditer(r'<Wheel\b[^>]*Pos="\(([^)]*)\)"', xml)]


def measure(blob: bytes, xml: str) -> dict:
    """the hang point (shackle pin) on the rear centerline: a flat spot (five rays agree to 12 mm, the tab's
    8 x 12 mm footprint) on the lowest steel near the back, preferring low and far back"""
    T = placed_tris(blob, xml)
    center = T[(T[:, :, 2].min(1) < 0.02) & (T[:, :, 2].max(1) > -0.02)]
    if len(center) < 50:
        raise SystemExit("could not read this truck's underside on its centerline (its mesh uses a layout this tool "
                         "cannot read). Give the hang point yourself with --at X Y Z (see the read-me)")
    rear = float(center[:, :, 0].min())
    cands = []
    for x in np.arange(rear + 0.02, rear + 0.85, 0.005):
        ys = [up_hits(center, x + dx, dz) for dx, dz in ((0, 0), (-.004, -.006), (.004, .006), (-.004, .006), (.004, -.006))]
        if any(y is None for y in ys) or max(ys) - min(ys) > 0.012:
            continue
        cands.append((round(float(x), 4), round(min(ys) - PIN_DROP, 4)))
    if not cands:
        raise SystemExit("could not find a flat spot under the rear centerline; use --at X Y Z")
    x, y = min(cands, key=lambda p: p[1] + 2.0 * (p[0] - rear))
    W = wheels(xml)
    note = ""
    if W:
        low = min(w[1] for w in W)
        if y - HANG < low - 0.30:
            note = (f"the pair's bottom ({y - HANG:.2f} m) is more than 0.30 m below the lowest wheel center ({low:.2f} m): "
                    "it may drag; check the picture")
    return {"at": [x, y, 0.0], "rear": rear, "tris": T, "note": note}


def picture(P: dict, out: Path, title: str, xml: str = "") -> Path:
    """side view (left: the rear half of the truck) and rear view (right), the truck's steel in gray, wheels and
    the ground line in blue, the pair (pin, shackle, 5.5 x 8 in body) in orange: a person looks before anything changes"""
    from PIL import Image, ImageDraw
    T, (hx, hy, hz) = P["tris"], P["at"]
    pts = T.reshape(-1, 3)
    W, H, S = 1600, 800, 320.0                        # px, px, px per meter
    im = Image.new("RGB", (W, H), (236, 238, 240)); d = ImageDraw.Draw(im)
    wh = wheels(xml)
    ground = None
    m = re.search(r'<CompatibleWheels[^>]*Scale="([\d.]+)"', xml)
    if wh and m:
        ground = min(w[1] for w in wh) - float(m.group(1))          # wheel class radius 1 x Scale (vanilla rule)
    views = [("SIDE: rear of the truck to the left", 0, lambda p: (p[0] - hx, p[1] - hy), (lambda w: w[0] - hx)),
             ("REAR: looking forward at the back", W // 2, lambda p: (-(p[2] - hz), p[1] - hy), (lambda w: -(w[2] - hz)))]
    for label, ox, proj, wproj in views:
        cx, cy = ox + (W // 2) // 3 if ox == 0 else ox + W // 4, int(H * 0.45)
        sel = pts[pts[:, 0] < hx + 2.2] if ox == 0 else pts[pts[:, 0] < hx + 0.8]
        for p in sel[:: max(1, len(sel) // 120000)]:
            u, v = proj(p)
            X, Y = cx + u * S, cy - v * S
            if ox <= X < ox + W // 2 and 0 <= Y < H:
                d.point((X, Y), fill=(80, 86, 94))
        if m and wh:
            r = float(m.group(1)) * S
            for w in wh:
                if ox == 0 and w[2] < 0:
                    continue
                X, Y = cx + wproj(w) * S, cy - (w[1] - hy) * S
                d.ellipse([X - r, Y - r, X + r, Y + r], outline=(60, 110, 200), width=2)
        if ground is not None:
            Y = cy - (ground - hy) * S
            d.line([(ox, Y), (ox + W // 2, Y)], fill=(60, 110, 200), width=2)
        d.line([(cx, cy), (cx, cy + 0.045 * S)], fill=(30, 30, 30), width=3)                    # shackle
        d.ellipse([cx - 0.07 * S, cy + 0.04 * S, cx + 0.07 * S, cy + HANG * S], outline=(255, 92, 0), width=3)
        d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=(255, 92, 0))
        d.text((ox + 12, 12), label, fill=(0, 0, 0))
    d.line([(W // 2, 0), (W // 2, H)], fill=(160, 160, 160), width=2)
    clear = f"bottom {((hy - HANG) - ground) / 0.0254:.1f} in above the ground" if ground is not None else ""
    d.text((12, H - 30), f"{title}   hang point (shackle pin) {f3(P['at'])} m   {clear}   {P['note']}", fill=(0, 0, 0))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return out


# ---------------------------------------------------------------- writing
def add_socket(xml: str, sock: str, at, frame: str | None) -> str:
    i = xml.find("<Truck")
    j = xml.find("</GameData>", i)
    if i < 0 or j < 0:
        raise SystemExit("no <Truck> ... </GameData> in the truck class")
    nl = "\r\n" if "\r\n" in xml else "\n"
    pf = f' ParentFrame="{frame}"' if frame else ""
    block = (f"\t{MARK}{nl}\t\t<AddonSockets>{nl}\t\t\t<Socket Names=\"{sock}\" Offset=\"{f3(at)}\"{pf} />{nl}"
             f"\t\t</AddonSockets>{nl}\t")
    return xml[:j] + block + xml[j:]


def remove_socket(xml: str) -> str:
    i = xml.find(MARK)
    if i < 0:
        return xml
    start = xml.rfind("\t", 0, i)
    start = i if start < 0 or "\n" in xml[start:i] else start
    end = xml.find("</AddonSockets>", i) + len("</AddonSockets>")
    tail = re.match(r"[\r\n\t ]*", xml[end:]).end()
    return xml[:start] + xml[end:][tail:] if tail else xml[:start] + xml[end:]


def rewrite(pak: Path, put: dict[str, bytes], drop: set[str]) -> None:
    """copy the pak with members replaced/added/removed (DEFLATE, like every mod pak); swap in at the end"""
    tmp = pak.with_name(pak.name + ".dsnutz_tmp")
    with zipfile.ZipFile(pak) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            if info.filename in put or info.filename in drop:
                continue
            dst.writestr(info.filename, src.read(info), compress_type=info.compress_type)
        for n, b in put.items():
            dst.writestr(n, b, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(tmp) as z:
        if z.testzip() is not None or any(z.read(n) != b for n, b in put.items()):
            tmp.unlink()
            raise SystemExit(f"{pak.name} did not read back -- nothing changed")
    os.replace(tmp, pak)


def game_running() -> bool:
    out = subprocess.run(["tasklist"], capture_output=True, text=True, creationflags=0x08000000).stdout
    return bool(re.search(r"^Expeditions\.exe\s", out, re.M | re.I))


def run(a) -> None:
    mod = Path(a.mod_dir)
    mod_id = re.sub(r"\D", "", mod.name) or "0"
    paks = [p for p in sorted(mod.glob("*.pak")) if p.name.lower() != "pc.pak"]
    main = next((p for p in paks if find_member(zipfile.ZipFile(p).namelist(), f"classes/trucks/{a.truck}.xml")), None)
    if not main:
        raise SystemExit(f"no classes/trucks/{a.truck}.xml in any pak in {mod}")
    pc = mod / "pc.pak"
    names = zipfile.ZipFile(main).namelist()
    cls = find_member(names, f"classes/trucks/{a.truck}.xml")
    pair_dir = cls.rsplit("/", 1)[0] + "/ds_nutz"
    xml = zipfile.ZipFile(main).read(cls).decode("utf-8-sig")
    sock = socket(a.truck, mod_id)
    if not a.plan and game_running():
        raise SystemExit("Expeditions is running: close the game first")
    if a.remove:
        pairs = {n for n in names if n.startswith(pair_dir + "/") and f"/{a.truck}_ds_nuts_" in n}
        rewrite(main, {cls: remove_socket(xml).encode("utf-8")}, pairs)
        with zipfile.ZipFile(main) as z:
            left = [n for n in z.namelist() if "/ds_nutz/" in n and n.endswith(".xml")]
        if not left:                                     # meshes + textures are shared by every truck in this mod
            rewrite(main, {}, {n for n in zipfile.ZipFile(main).namelist() if n.startswith("prebuild/meshes/trucks_ds_nutz_")})
            if pc.is_file():
                rewrite(pc, {}, {n for n in zipfile.ZipFile(pc).namelist() if "/trucks_ds_nutz_" in n})
        print(f"removed D's Nutz from {a.truck} in {main.name}")
        return
    if MARK in xml or any(m in xml for m in OTHER_MARKS) or re.search(r'Socket Names="DsNuts', xml):
        raise SystemExit(f"{a.truck} already has a D's Nutz hitch slot (run with --remove first to redo it)")
    blob = mesh_blob(truck_mesh_ref(xml), [main, pc] + paks)
    P = {"at": [float(v) for v in a.at], "tris": placed_tris(blob, xml), "note": ""} if a.at else measure(blob, xml)
    if a.nudge:
        P["at"] = [round(P["at"][i] + float(a.nudge[i]), 4) for i in range(3)]
    frame = parent_frame(blob, xml)
    pic = picture(P, gamepaths.media_root().parent / "DsNutz" / f"{a.truck}_hitch.png", a.truck, xml)
    print(f"{a.truck}: hang point (shackle pin) {f3(P['at'])}, slot {sock}, moves with {frame or 'the truck root'}")
    if P["note"]:
        print("  NOTE:", P["note"])
    print(f"  picture: {pic}")
    if a.plan:
        return
    rel = Path(a.release_dir) if a.release_dir else find_release(mods_root())
    tpl, meshes, tex = release_parts(rel)
    put = {cls: add_socket(xml, sock, P["at"], frame).encode("utf-8")}
    for key, t in tpl.items():
        put[f"{pair_dir}/{a.truck}_ds_nuts_{key}.xml"] = pair_xml(t, sock).encode("utf-8")
    put.update(meshes)
    for p in (main, pc):
        bak = p.with_name(p.name + BAK)
        if p.is_file() and not bak.exists():
            shutil.copy2(p, bak)
    rewrite(main, put, set())
    if pc.is_file():
        rewrite(pc, tex, set())
    else:
        with zipfile.ZipFile(pc, "w", zipfile.ZIP_DEFLATED) as z:
            for n, b in tex.items():
                z.writestr(n, b)
    print(f"done: {len(tpl)} pairs of D's Nutz + slot {sock} in {main.name}, textures in pc.pak "
          f"(backups *{BAK}). Start the game, open {a.truck} in the garage, look in Rear.")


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
    print(f"D's Nutz for truck mods {VERSION} -- hangs D's Nutz off a truck from a mod.\n")
    mods = mods_root()
    find_release(mods)                                   # say so now, before any questions
    dirs = [d for d in sorted(mods.glob("*")) if d.is_dir() and d.name != str(RELEASE_ID) and trucks_in(d)] \
        if mods.is_dir() else []
    if not dirs:
        raise SystemExit(f"no truck mods found in {mods}; run with --mod-dir <folder>")
    label = {f"{d.name}  ({', '.join(trucks_in(d))})": d for d in dirs}
    a.mod_dir = str(label[ask("Which mod?", list(label))])
    names = trucks_in(Path(a.mod_dir))
    a.truck = names[0] if len(names) == 1 else ask("Which truck?", names)
    a.remove = ask("Add or remove?", ["add D's Nutz", "remove D's Nutz"]).startswith("remove")
    if not a.remove:
        a.plan = True
        run(a)
        try:
            os.startfile(str(gamepaths.media_root().parent / "DsNutz" / f"{a.truck}_hitch.png"))   # noqa
        except Exception:
            pass
        if input("\nLook at the picture. Hang D's Nutz there? (y/N): ").strip().lower() != "y":
            raise SystemExit("nothing changed (to move the spot, run with --nudge DX DY DZ; see the read-me)")
        a.plan = False
    run(a)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Hang D's Nutz off a truck from a mod (Expeditions, PC)")
    ap.add_argument("--mod-dir", help="the truck mod's folder in ...\\Mods\\.modio\\mods\\<id>")
    ap.add_argument("--truck", help="the truck class name (classes/trucks/<name>.xml)")
    ap.add_argument("--plan", action="store_true", help="measure and save the picture only")
    ap.add_argument("--remove", action="store_true", help="take D's Nutz out again")
    ap.add_argument("--nudge", nargs=3, metavar=("DX", "DY", "DZ"), help="move the hang point (meters)")
    ap.add_argument("--at", nargs=3, metavar=("X", "Y", "Z"), help="use this hang point (meters, model space)")
    ap.add_argument("--release-dir", help="the installed D's Nutz folder, if it is not found by itself")
    a = ap.parse_args(argv)
    if not a.mod_dir:
        interactive(a)
    else:
        if not a.truck:
            names = trucks_in(Path(a.mod_dir))
            if len(names) != 1:
                raise SystemExit(f"pick a truck with --truck: {', '.join(names) or 'none found'}")
            a.truck = names[0]
        run(a)
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except SystemExit as e:
        if e.code not in (0, None):
            print(e.code if isinstance(e.code, str) else f"error {e.code}")
        rc = 0 if e.code in (0, None) else 1
    if getattr(sys, "frozen", False) and len(sys.argv) == 1:
        input("\nPress Enter to close.")
    sys.exit(rc)
