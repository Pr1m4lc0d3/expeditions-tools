"""Sticker spots for truck MODS: scan the body, show the spots, let a person place them, then install.

The Windows apps (Sticker Maker) stay with the game's own trucks. A mod truck needs someone to look: every body is
modelled differently, and a spot that crosses a door seam or a badge looks wrong. So this tool proposes, draws a
picture, and waits; a person (helped by their AI assistant) moves the spots until they sit right, and only then
installs them. Each spot it installs is a stock-style sticker add-on, so the garage's own sticker menu works on it
with every sticker the game has: the stock ones and, with Sticker Maker installed, My Sticker 1-10.

    python sticker_spots.py trucks                                 every truck in your installed mods
    python sticker_spots.py scan    --mod ID --truck NAME          propose spots -> plan (.json) + picture (.png)
    python sticker_spots.py preview --mod ID --truck NAME          redraw the picture from the plan
    python sticker_spots.py set     --mod ID --truck NAME --spot door_r --centre 0.94 0.80 --size 0.6
    python sticker_spots.py add     --mod ID --truck NAME --spot tailgate --view top --centre -2.4 0 --size 0.5
    python sticker_spots.py drop    --mod ID --truck NAME --spot roof
    python sticker_spots.py install --mod ID --truck NAME          write the spots into the mod (game closed)
    python sticker_spots.py remove  --mod ID --truck NAME          take out exactly what install added

Coordinates are metres in the truck's own space, as the picture's rulers show them: in the left/right views x runs
along the truck (front is +x) and y is height; in the top view x runs along the truck and y across it (+y = the
truck's left side). --mod-dir DIR works instead of --mod ID for a mod folder somewhere else.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import struct
import sys
import zipfile
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if not (HERE / "saber").is_dir() and (HERE.parent / "saber").is_dir():     # the toolkit copy: saber/ one up
    sys.path.insert(1, str(HERE.parent))
import autofit                 # noqa: E402  body reading, spot finding, depth maps
import patch_writer as pw       # noqa: E402  a patch mesh from the converted grid template, no Blender
import spots_game as game       # noqa: E402  game paths, safe pak writing

VERSION = "1.0.0"
PREFIX = "stickerspots"
MARK = "<!-- sticker spots (sticker_spots.py) -->"
MAT = "sticker_custom_mat"      # the template's material name: it is also written in the geometry, so it stays
CAMERA = {"door_l": "side_l_sticker", "door_r": "side_r_sticker", "hood": "capote_sticker", "roof": "roof_sticker"}
VIEWS = ("left", "right", "top")
AXES = {"left": ([-1.0, 0.0], [0.0, -1.0]), "right": ([1.0, 0.0], [0.0, -1.0]), "top": ([0.0, 1.0], [1.0, 0.0])}
SEAM_DEG = 12.0                 # neighbouring surface normals further apart than this = an edge, gap or crease


# ------------------------------------------------------------------ the truck
def mod_folder(a) -> Path:
    if a.mod_dir:
        return Path(a.mod_dir)
    if not a.mod:
        raise SystemExit("say which mod: --mod <id> (see 'trucks') or --mod-dir <folder>")
    d = game.mods_dir() / str(a.mod)
    if not d.is_dir():
        raise SystemExit(f"no installed mod {a.mod} in {game.mods_dir()}; 'trucks' lists what is there")
    return d


def main_pak(mod: Path, truck: str | None = None) -> Path:
    """the pak that holds the truck's class (most truck mods: one pak plus pc.pak)"""
    paks = sorted(p for p in mod.glob("*.pak") if p.name.lower() != "pc.pak")
    if truck:
        for p in paks:
            with zipfile.ZipFile(p) as z:
                if f"classes/trucks/{truck}.xml" in z.namelist():
                    return p
    if len(paks) != 1:
        raise SystemExit(f"expected one main pak in {mod}, found {[p.name for p in paks]}")
    return paks[0]


def truck_class(z: zipfile.ZipFile, truck: str) -> str:
    member = f"classes/trucks/{truck}.xml"
    if member not in z.namelist():
        have = [n[15:-4] for n in z.namelist() if re.match(r"classes/trucks/[^/]+\.xml$", n)]
        raise SystemExit(f"no truck {truck!r} in this mod; it has: {', '.join(have)}")
    return member


def body_blob(z: zipfile.ZipFile, xml: str) -> bytes:
    m = re.search(r'<PhysicsModel[^>]*Mesh="trucks/([^"]+)"', xml) or re.search(r'Mesh="trucks/([^"]+)"', xml)
    if not m:
        raise SystemExit("the truck class names no body mesh")
    key = "prebuild/meshes/trucks_" + m.group(1).replace("/", "_")
    if key not in z.namelist():
        raise SystemExit(f"the truck's body mesh {key} is not in the mod")
    return z.read(key)


def load_body(mod: Path, truck: str) -> tuple[np.ndarray, bytes]:
    with zipfile.ZipFile(main_pak(mod, truck)) as z:
        blob = body_blob(z, z.read(truck_class(z, truck)).decode("utf-8"))
    return autofit.body_triangles(blob), blob


AXES3 = {"top": (0, 2, 1, +1), "left": (0, 1, 2, +1), "right": (0, 1, 2, -1)}


def maps_for(T: np.ndarray) -> dict:
    """the three views of the body. They take a while on a big body, and every set/preview redraw needs them,
    so they are kept beside the plans, keyed by the body's own bytes (a mod update makes new ones)"""
    key = "v1_" + format(zlib.crc32(np.ascontiguousarray(T, np.float32).tobytes()), "08x")
    f = work_dir() / "views" / f"{key}.npz"
    if f.exists():
        try:
            z = np.load(f)
            out = {}
            for v, (a, b, c, s) in AXES3.items():
                m = autofit.Depth.__new__(autofit.Depth)
                m.a, m.b, m.c, m.sign = a, b, c, s
                m.D, m.N, m.lo = z[f"{v}_D"], z[f"{v}_N"].astype(float), z[f"{v}_lo"]
                out[v] = m
            return out
        except Exception:                       # noqa: BLE001  a damaged cache is just rebuilt
            pass
    out = {v: autofit.Depth(T, a, b, c, s) for v, (a, b, c, s) in AXES3.items()}
    f.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(f, **{f"{v}_{k}": getattr(m, k) if k != "N" else m.N.astype(np.float32)
                              for v, m in out.items() for k in ("D", "N", "lo")})
    return out


def slug(truck: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", truck.lower()).strip("_")


def names(truck: str, kind: str) -> dict:
    base = f"{PREFIX}_{slug(truck)}_{kind}"
    return {"class": base, "mesh": base, "socket": f"StickerSpots_{truck}_{kind}"}


# ------------------------------------------------------------------ plan
def work_dir() -> Path:
    """plans and pictures live beside the player's other Expeditions files, never inside a mod's folder"""
    d = game.base_dir().parent / "StickerSpots"
    d.mkdir(parents=True, exist_ok=True)
    return d


def plan_path(mod: Path, truck: str) -> Path:
    return work_dir() / f"{mod.name}_{truck}.json"


def picture_path(mod: Path, truck: str) -> Path:
    return work_dir() / f"{mod.name}_{truck}.png"


def to_plan(spots: list[dict]) -> list[dict]:
    keep = ("kind", "view", "centre", "right", "down", "w", "h")
    return [{k: (np.round(np.asarray(s[k], float), 4).tolist() if isinstance(s[k], (list, tuple, np.ndarray)) else
                 (round(float(s[k]), 4) if k in ("w", "h") else s[k])) for k in keep} for s in spots]


def read_plan(mod: Path, truck: str) -> list[dict]:
    p = plan_path(mod, truck)
    if not p.exists():
        raise SystemExit(f"no plan for {truck} yet: run 'scan' first ({p})")
    plan = json.loads(p.read_text(encoding="utf-8"))
    kinds = [s["kind"] for s in plan]
    for s in plan:
        if s.get("view") not in VIEWS:
            raise SystemExit(f"spot {s.get('kind')}: view must be one of {VIEWS}")
        if not re.fullmatch(r"[a-z0-9_]{1,24}", s["kind"]):
            raise SystemExit(f"spot name {s['kind']!r}: use a-z, 0-9 and _ only (24 at most)")
        if not (0.05 <= float(s["w"]) <= 3 and 0.05 <= float(s["h"]) <= 3):
            raise SystemExit(f"spot {s['kind']}: size must be 0.05 to 3 m")
    if len(set(kinds)) != len(kinds):
        raise SystemExit("two spots share a name; every spot needs its own")
    return plan


def write_plan(mod: Path, truck: str, plan: list[dict]) -> None:
    plan_path(mod, truck).write_text(json.dumps(plan, indent=1), encoding="utf-8")


def from_plan(plan: list[dict], maps: dict) -> list[dict]:
    return [dict(s, map=maps[s["view"]]) for s in plan]


# ------------------------------------------------------------------ seams and the picture
def edges(m: autofit.Depth) -> np.ndarray:
    """True where the surface turns sharply between neighbouring pixels: panel gaps, door seams, body lines,
    badges, handles, the body's outline"""
    N = m.N; D = m.D
    e = np.zeros(D.shape, bool)
    for dy, dx in ((0, 1), (1, 0)):
        a = N[: N.shape[0] - dy, : N.shape[1] - dx]; b = N[dy:, dx:]
        cos = np.clip((a * b).sum(-1), -1, 1)
        turn = np.degrees(np.arccos(cos)) > SEAM_DEG
        da, db = D[: D.shape[0] - dy, : D.shape[1] - dx], D[dy:, dx:]
        step = np.abs(np.nan_to_num(da - db, nan=1.0)) > 0.01          # a gap or a hole is a step in depth too
        e[: e.shape[0] - dy, : e.shape[1] - dx] |= turn | step
    return e


def _box(m: autofit.Depth, s: dict, shrink: float = 0.0) -> tuple[int, int, int, int]:
    """the spot's rectangle in map pixels (x0, y0, x1, y1), shrunk by a fraction each side"""
    cx, cy = s["centre"]; hw = s["w"] / 2 * (1 - shrink); hh = s["h"] / 2 * (1 - shrink)
    side = s["view"] in ("left", "right")
    ax, by = (hw, hh) if side else (hh, hw)          # top view: the sticker's width runs across the truck (y)
    x0 = int(round((cx - ax - m.lo[0]) / autofit.RES)); x1 = int(round((cx + ax - m.lo[0]) / autofit.RES))
    y0 = int(round((cy - by - m.lo[1]) / autofit.RES)); y1 = int(round((cy + by - m.lo[1]) / autofit.RES))
    return x0, y0, x1, y1


def check(s: dict, m: autofit.Depth, E: np.ndarray) -> list[str]:
    """what is wrong with a spot, in words a person can act on (empty = it sits on clear, flat paint)"""
    x0, y0, x1, y1 = _box(m, s, 0.04)
    H, W = m.D.shape
    if x0 < 0 or y0 < 0 or x1 >= W or y1 >= H:
        return ["runs off the body"]
    out = []
    D = m.D[y0:y1 + 1, x0:x1 + 1]
    if np.isnan(D).mean() > 0.02:
        out.append(f"{np.isnan(D).mean():.0%} of it hangs over nothing (a window, wheel arch or the body's edge)")
    e = E[y0:y1 + 1, x0:x1 + 1]
    cols = e.mean(axis=0); rows = e.mean(axis=1)
    if (cols > 0.5).any():
        xs = np.nonzero(cols > 0.5)[0]
        out.append("a line runs top to bottom through it at x = "
                   + ", ".join(f"{(x0 + x) * autofit.RES + m.lo[0]:.2f}" for x in _groups(xs))
                   + " (a door seam or panel edge?)")
    if (rows > 0.5).any():
        ys = np.nonzero(rows > 0.5)[0]
        out.append("a line runs across it at y = "
                   + ", ".join(f"{(y0 + y) * autofit.RES + m.lo[1]:.2f}" for y in _groups(ys))
                   + " (a body line, crease or panel edge?)")
    busy = e.mean()
    if busy > 0.08 and not out:
        out.append(f"{busy:.0%} of it is edges or detail (a badge, handle or vent?)")
    return out


def _groups(idx: np.ndarray) -> list[float]:
    """runs of neighbouring indices -> the middle of each run"""
    out, start = [], idx[0]
    for a, b in zip(idx, list(idx[1:]) + [None]):
        if b is None or b != a + 1:
            out.append((start + a) / 2); start = b
    return out


def draw(spots: list[dict], maps: dict, title: str, png: Path) -> tuple[Path, dict]:
    """left, top, right views shaded by surface angle (seams and edges show dark), metre rulers, each spot
    boxed and labelled; returns the picture and each spot's problems"""
    from PIL import Image, ImageDraw
    S = 2                                            # pixels per map pixel
    tiles, problems = [], {}
    for view in ("left", "top", "right"):
        m = maps[view]
        sh = np.abs(m.N[..., {"left": 2, "right": 2, "top": 1}[view]]) ** 3
        img = (40 + 200 * sh).astype(np.uint8)
        E = edges(m)
        img[E] = 25
        img[np.isnan(m.D)] = 12
        im = Image.fromarray(img[::-1]).convert("RGB")
        if view == "left":                           # seen from the left, the front points left
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        im = im.resize((im.width * S, im.height * S), Image.NEAREST)
        canvas = Image.new("RGB", (im.width, im.height + 46), (18, 18, 22))
        canvas.paste(im, (0, 22))
        d = ImageDraw.Draw(canvas)
        Hh, Ww = m.D.shape

        def px(x, y):
            u = (x - m.lo[0]) / autofit.RES
            if view == "left":
                u = Ww - 1 - u
            return u * S, 22 + (Hh - 1 - (y - m.lo[1]) / autofit.RES) * S

        lo0, hi0 = m.lo[0], m.lo[0] + Ww * autofit.RES
        for xm in np.arange(np.ceil(lo0 * 2) / 2, hi0, 0.5):
            u, _ = px(xm, m.lo[1])
            d.line([u, 22 + Hh * S, u, 22 + Hh * S + 6], fill=(120, 200, 120))
            d.text((u + 2, 22 + Hh * S + 6), f"{xm:g}", fill=(120, 200, 120))
        lo1, hi1 = m.lo[1], m.lo[1] + Hh * autofit.RES
        for ym in np.arange(np.ceil(lo1 * 2) / 2, hi1, 0.5):
            _, v = px(lo0 if view != "left" else hi0, ym)
            d.line([0, v, 6, v], fill=(120, 200, 120))
            d.text((8, v - 6), f"{ym:g}", fill=(120, 200, 120))
        d.text((4, 4), {"left": "LEFT side (front to the left)", "right": "RIGHT side (front to the right)",
                        "top": "TOP (front to the right, truck's left at the top)"}[view], fill=(230, 230, 230))
        for s in spots:
            if s["view"] != view:
                continue
            bad = check(s, m, E)
            problems[s["kind"]] = bad
            x0, y0, x1, y1 = _box(m, s)
            a0, b0 = px(x0 * autofit.RES + m.lo[0], y1 * autofit.RES + m.lo[1])
            a1, b1 = px(x1 * autofit.RES + m.lo[0], y0 * autofit.RES + m.lo[1])
            col = (255, 170, 40) if bad else (60, 220, 90)
            d.rectangle([min(a0, a1), b0, max(a0, a1), b1], outline=col, width=3)
            cx, cy = px(*s["centre"])
            d.line([cx - 6, cy, cx + 6, cy], fill=col); d.line([cx, cy - 6, cx, cy + 6], fill=col)
            d.text((min(a0, a1) + 4, b0 + 4), s["kind"], fill=(255, 230, 60))
        tiles.append(canvas)
    W = sum(t.width for t in tiles) + 20 * (len(tiles) - 1)
    out = Image.new("RGB", (W, max(t.height for t in tiles) + 30), (18, 18, 22))
    ImageDraw.Draw(out).text((6, 8), title + "   green = clear paint, amber = something under it: read the note and look",
                             fill=(240, 240, 240))
    x = 0
    for t in tiles:
        out.paste(t, (x, 30)); x += t.width + 20
    out.save(png)
    return png, problems


def report(spots: list[dict], problems: dict) -> None:
    for s in spots:
        c = s["centre"]
        print(f"  {s['kind']:10s} {s['view']:5s} centre {c[0]:.2f} {c[1]:.2f}  size {s['w']:.2f} x {s['h']:.2f} m"
              + ("" if not problems.get(s["kind"]) else "   LOOK: " + "; ".join(problems[s["kind"]])))


def show(mod: Path, truck: str, T: np.ndarray, title: str) -> None:
    maps = maps_for(T)
    spots = from_plan(read_plan(mod, truck), maps)
    png, problems = draw(spots, maps, title, picture_path(mod, truck))
    print(f"plan:    {plan_path(mod, truck)}\npicture: {png}")
    report(spots, problems)


# ------------------------------------------------------------------ what install writes
def overrides() -> str:
    """every sticker picture the game has, read from the installed stock sticker mesh (My Sticker 1-10 included
    when Sticker Maker is installed), pointed at this patch's material"""
    with zipfile.ZipFile(game.client() / "shared.pak") as z:
        b = z.read("[meshes]/trucks_don_71_stuff_don_71_stuff")
    x = b[4:4 + struct.unpack_from("<I", b)[0]].decode("utf-8")
    blocks = re.findall(r"<MaterialOverride\b[^>]*?/>", x, re.S)
    blocks = [re.sub(r'TargetMaterialName="[^"]*"', f'TargetMaterialName="{MAT}"', b) for b in blocks
              if "outside_sticker_1x1_trex_01_mat" in b]
    if len(blocks) < 52:
        raise SystemExit(f"the game's sticker list looks wrong ({len(blocks)} pictures); nothing was changed")
    return "\n\t\t".join(blocks)


def header() -> str:
    return (f"<CombineXMesh>\n\t<MaterialOverrides>\n\t\t{overrides()}\n\t</MaterialOverrides>\n"
            f'\t<Material\n\t\tName="{MAT}"\n\t\tAlbedoMap="trucks/outside_sticker_1x1_trex__d_a.tga"\n'
            f'\t\tNormalMap="trucks/outside_sticker_1x1_trex__n_d.tga"\n'
            f'\t\tShadingMap="trucks/outside_sticker_1x1_trex__sh_d.tga"\n\t\tAlphaKill="true"\n\t/>\n</CombineXMesh>\n')


def patch(spot: dict, head: str) -> bytes:
    blob = pw.write((game.KIT / "meshes" / "sk_grid.mesh").read_bytes(), autofit.sampler(spot, 1.0))   # lifts 4 mm
    _, geo = game.split_mesh(blob)
    return game.join_mesh(head, geo)


def addon(truck: str, kind: str) -> str:
    n = names(truck, kind)
    return f"""<TruckAddon>
\t<PhysicsModel Mesh="trucks/{n['mesh']}" />
\t<GameData
\t\tCameraPreset="{CAMERA.get(kind, 'side_l_sticker')}"
\t\tCategory="sticker_exterior"
\t\tPrice="1000"
\t\tUnlockByExploration="false"
\t\tUnlockByRank="1"
\t\tIsCustomizable="false"
\t>
\t\t<UiDesc
\t\t\tUiDesc="UI_STUFF_CAPOTE_STICKER_DESC"
\t\t\tUiIcon30x30=""
\t\t\tUiIcon40x40=""
\t\t\tUiName="UI_STUFF_CAPOTE_STICKER_1x1_NAME"
\t\t/>
\t\t<InstallSocket Type="{n['socket']}" />
\t</GameData>
</TruckAddon>
"""


def presets(classes: list[str]) -> str:
    rows = "".join(f'\t<Truck _template="OutsideSticker1x1" Name="{c}" />\n' for c in classes)
    return f'<_templates Include="trucks" />\n<TruckSet>\n{rows}</TruckSet>\n'


def with_sockets(xml: str, socks: list[str]) -> str:
    nl = "\r\n" if "\r\n" in xml else "\n"
    while (i := xml.find(MARK)) >= 0:
        xml = xml[:xml.rfind(nl, 0, i)] + xml[xml.find("</AddonSockets>", i) + len("</AddonSockets>"):]
    if not socks:
        return xml
    end = xml.rfind("</AddonSockets>")
    if end < 0:
        raise SystemExit("the truck class has no AddonSockets block")
    end += len("</AddonSockets>")
    ind = re.search(r"([ \t]*)</AddonSockets>$", xml[:end]).group(1)
    block = (f"{nl}{ind}{MARK}{nl}{ind}<AddonSockets>"
             + "".join(f'{nl}{ind}\t<Socket Names="{s}" />' for s in socks) + f"{nl}{ind}</AddonSockets>")
    return xml[:end] + block + xml[end:]


def worn(classes: list[str], mod_id: str) -> list[str]:
    """which of these sticker classes a save has fitted on a truck (a save names a mod part <class>_<mod id>)"""
    hits = set()
    for f in (game.base_dir() / "storage").glob("*/*.dat"):
        if "backupSlots" in f.parts:
            continue
        b = f.read_bytes()
        if not b.startswith(b"{"):
            try:
                b = zlib.decompress(b[4:])
            except Exception:                   # noqa: BLE001
                continue
        for c in classes:
            if f'"name":"{c}_{mod_id}"'.encode() in b:
                hits.add(c)
    return sorted(hits)


# ------------------------------------------------------------------ commands
def cmd_trucks(a) -> None:
    base = game.mods_dir()
    if not base.is_dir():
        raise SystemExit(f"no installed mods found in {base}")
    for d in sorted(base.iterdir(), key=lambda p: p.name):
        if not d.name.isdigit():
            continue
        try:
            title = json.loads((d / "modio.json").read_text(encoding="utf-8")).get("name", "")
        except (OSError, ValueError):
            title = ""
        for p in sorted(d.glob("*.pak")):
            if p.name.lower() == "pc.pak":
                continue
            try:
                with zipfile.ZipFile(p) as z:
                    trucks = []
                    for n in z.namelist():
                        if re.match(r"classes/trucks/[^/]+\.xml$", n) and b"<Truck" in z.read(n)[:400]:
                            trucks.append(n[15:-4])
            except (zipfile.BadZipFile, OSError):
                continue
            for t in trucks:
                print(f"--mod {d.name} --truck {t}    ({title})")


def cmd_scan(a, mod: Path) -> None:
    T, blob = load_body(mod, a.truck)
    spots = autofit.find(T, log=lambda *_: None, hint=autofit.hints(blob))
    write_plan(mod, a.truck, to_plan(spots))
    show(mod, a.truck, T, f"{a.truck}: proposed sticker spots")


def cmd_preview(a, mod: Path) -> None:
    T, _ = load_body(mod, a.truck)
    show(mod, a.truck, T, f"{a.truck}: sticker spots")


def cmd_set(a, mod: Path) -> None:
    plan = read_plan(mod, a.truck)
    hit = [s for s in plan if s["kind"] == a.spot]
    if not hit:
        raise SystemExit(f"no spot {a.spot!r}; the plan has: {', '.join(s['kind'] for s in plan)}")
    s = hit[0]
    if a.centre:
        s["centre"] = [round(a.centre[0], 4), round(a.centre[1], 4)]
    if a.size:
        s["w"] = round(a.size[0], 4); s["h"] = round(a.size[-1], 4)
    if a.name:
        s["kind"] = a.name
    write_plan(mod, a.truck, plan)
    cmd_preview(a, mod)


def cmd_add(a, mod: Path) -> None:
    plan = read_plan(mod, a.truck) if plan_path(mod, a.truck).exists() else []
    if any(s["kind"] == a.spot for s in plan):
        raise SystemExit(f"there is already a spot {a.spot!r}; use 'set' to move it")
    if not (a.view and a.centre):
        raise SystemExit("add needs --view (left, right or top) and --centre X Y")
    right, down = AXES[a.view]
    size = a.size or [0.5]
    plan.append({"kind": a.spot, "view": a.view, "centre": [round(a.centre[0], 4), round(a.centre[1], 4)],
                 "right": right, "down": down, "w": round(size[0], 4), "h": round(size[-1], 4)})
    write_plan(mod, a.truck, plan)
    cmd_preview(a, mod)


def cmd_drop(a, mod: Path) -> None:
    plan = read_plan(mod, a.truck)
    left = [s for s in plan if s["kind"] != a.spot]
    if len(left) == len(plan):
        raise SystemExit(f"no spot {a.spot!r}; the plan has: {', '.join(s['kind'] for s in plan)}")
    write_plan(mod, a.truck, left)
    cmd_preview(a, mod)


def rewrite(pak: Path, put: dict[str, bytes], drop) -> None:
    bak = pak.with_name(pak.name + ".stickerspots_bak")
    if not bak.exists():
        shutil.copy2(pak, bak)
    else:
        with zipfile.ZipFile(bak) as z:
            if any(PREFIX in n for n in z.namelist()):
                print(f"note: {bak.name} already holds sticker spots, so it is not the original; "
                      f"'remove' still takes every spot out of {pak.name}")
    m = game.read_pak(pak)
    for k in [k for k in m if drop(k)]:
        del m[k]
    m.update(put)
    game.write_pak(pak, m)


def installed(z: zipfile.ZipFile, truck: str) -> list[str]:
    mine = f"classes/trucks/{PREFIX}/{PREFIX}_{slug(truck)}_"
    return [n.rsplit("/", 1)[1][:-4] for n in z.namelist() if n.startswith(mine) and n.endswith(".xml")]


def cmd_install(a, mod: Path) -> None:
    if game.game_running():
        raise SystemExit("close the game and the map editor first")
    pak = main_pak(mod, a.truck)
    with zipfile.ZipFile(pak) as z:
        member = truck_class(z, a.truck)
        xml = z.read(member).decode("utf-8")
        T = autofit.body_triangles(body_blob(z, xml))
        others = z.read(f"classes/customization_presets/{PREFIX}.xml").decode("utf-8") \
            if f"classes/customization_presets/{PREFIX}.xml" in z.namelist() else ""
        before = installed(z, a.truck)
    spots = from_plan(read_plan(mod, a.truck), maps_for(T))
    if not spots:
        raise SystemExit("the plan has no spots; use 'remove' to take them all off")
    gone = [c for c in before if c not in {names(a.truck, s["kind"])["class"] for s in spots}]
    if gone and (w := worn(gone, mod.name)):
        raise SystemExit(f"a truck in your saves wears a sticker on {', '.join(w)}; put that spot back in the plan "
                         f"(or take the sticker off in the garage first). Nothing was changed.")
    head = header()
    put, classes = {}, []
    for s in spots:
        n = names(a.truck, s["kind"])
        put[f"prebuild/meshes/trucks_{n['mesh']}"] = patch(s, head)
        put[f"classes/trucks/{PREFIX}/{n['class']}.xml"] = addon(a.truck, s["kind"]).encode("utf-8")
        classes.append(n["class"])
    keep = [c for c in re.findall(r'Name="([^"]+)"', others) if not c.startswith(f"{PREFIX}_{slug(a.truck)}_")]
    put[f"classes/customization_presets/{PREFIX}.xml"] = presets(keep + classes).encode("utf-8")
    put[member] = with_sockets(xml, [names(a.truck, s["kind"])["socket"] for s in spots]).encode("utf-8")
    mine = f"{PREFIX}_{slug(a.truck)}_"
    rewrite(pak, put, lambda k: mine in k)
    with zipfile.ZipFile(pak) as z:
        ok = all(k in z.namelist() for k in put) and sorted(installed(z, a.truck)) == sorted(classes)
    if not ok:
        raise SystemExit(f"{pak.name} did not read back with every spot in it; run install again")
    print(f"installed {len(spots)} sticker spot(s) on {a.truck}: {', '.join(s['kind'] for s in spots)}\n"
          f"backup of the mod's pak: {pak.name}.stickerspots_bak\n"
          f"in the game: garage -> {a.truck} -> Accessories -> Exterior stickers")


def cmd_remove(a, mod: Path) -> None:
    if game.game_running():
        raise SystemExit("close the game and the map editor first")
    pak = main_pak(mod, a.truck)
    with zipfile.ZipFile(pak) as z:
        member = truck_class(z, a.truck)
        xml = z.read(member).decode("utf-8")
        others = z.read(f"classes/customization_presets/{PREFIX}.xml").decode("utf-8") \
            if f"classes/customization_presets/{PREFIX}.xml" in z.namelist() else ""
        before = installed(z, a.truck)
    if not before and MARK not in xml:
        print(f"{a.truck} has no sticker spots from this tool; nothing to do")
        return
    if (w := worn(before, mod.name)) and not a.force:
        raise SystemExit(f"a truck in your saves wears a sticker on {', '.join(w)}. Take it off in the garage first, "
                         f"or add --force (the save then names a part that is gone). Nothing was changed.")
    mine = f"{PREFIX}_{slug(a.truck)}_"
    keep = [c for c in re.findall(r'Name="([^"]+)"', others) if not c.startswith(mine)]
    put = {member: with_sockets(xml, []).encode("utf-8")}
    if keep:
        put[f"classes/customization_presets/{PREFIX}.xml"] = presets(keep).encode("utf-8")
    rewrite(pak, put, lambda k: mine in k or (not keep and k == f"classes/customization_presets/{PREFIX}.xml"))
    print(f"sticker spots taken off {a.truck}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="sticker_spots", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n\n", 2)[2])
    ap.add_argument("command", choices=("trucks", "scan", "preview", "set", "add", "drop", "install", "remove"))
    ap.add_argument("--mod", help="the installed mod's id (its folder name under Mods\\.modio\\mods)")
    ap.add_argument("--mod-dir", help="the mod's folder, instead of --mod")
    ap.add_argument("--truck", help="the truck's class name (see 'trucks')")
    ap.add_argument("--spot", help="the spot's name: door_l, door_r, hood, roof, or your own (a-z, 0-9, _)")
    ap.add_argument("--centre", "--center", type=float, nargs=2, metavar=("X", "Y"), help="metres, as the rulers show")
    ap.add_argument("--size", type=float, nargs="+", metavar="M", help="width (and height) in metres")
    ap.add_argument("--view", choices=VIEWS, help="for 'add': which picture the spot is drawn in")
    ap.add_argument("--name", help="for 'set': rename the spot")
    ap.add_argument("--force", action="store_true", help="for 'remove': even when a save wears one of the stickers")
    ap.add_argument("--version", action="version", version=f"sticker_spots {VERSION}")
    a = ap.parse_args(argv)
    if a.command == "trucks":
        cmd_trucks(a)
        return 0
    if not a.truck:
        raise SystemExit("say which truck: --truck NAME (see 'trucks')")
    if a.command in ("set", "add", "drop") and not a.spot:
        raise SystemExit(f"{a.command} needs --spot NAME")
    mod = mod_folder(a)
    {"scan": cmd_scan, "preview": cmd_preview, "set": cmd_set, "add": cmd_add, "drop": cmd_drop,
     "install": cmd_install, "remove": cmd_remove}[a.command](a, mod)
    return 0


if __name__ == "__main__":
    sys.exit(main())
