"""Developer step: work out which of the game's own rims fit which of the game's wheel sets -> catalog.json (shipped).

    python build_catalog.py

A rim goes into a set only if, for the trucks that use the set:
  fit   its bead radius and face depth match a rim the set already has (measured on the meshes)
  lugs  its lug count suits the truck (read off face-on pictures; "hidden" nuts follow the size class the game uses them on)
  hub   the hub it shows is one the set's own rims already show (the hub belongs to the axle), or a cap that hides the hub
  new   it isn't a resized copy of a rim the set already has (same triangle count and lugs = the same model)
Lug counts, hub kinds: I:/Expeditions/Custom Items/Wheel Library/lugs (lugs.json, hubs.json, shapes.json).
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in ("wheel-maker", "fob-modules"):
    sys.path.insert(0, str(HERE.parent / p))
import fit  # noqa: E402
import wheel_options as wo  # noqa: E402

LIB = Path("I:/Expeditions/Custom Items/Wheel Library/lugs")
ORIG = Path("I:/Expeditions/Toolkit/RE/backups/wheellib_members")     # originals of members our own tests changed
LUGS_OK = {"SCOUT": {5, 6}, "OFFROAD": {6, 8, 9, 10, "6 wedge"}, "HEAVY": {8, 9, 10, 12, 18, "6 wedge"}}
LUGS_TRUCK = {"harvester_scout_800": {5}, "ford_f150_raptor": {6}, "ford_f450_limited": {10}}
MOD_TRUCKS_TOO = {"wheels_scout2"}      # sets mod trucks use as well (5-lug Jeeps): no rim with 6 visible nuts (11-24)
CAPS = {"plain cap", "cap notched for the lugs"}                       # they hide the hub
NEVER = re.compile(r"material_test|invisible|drone")
SUFFIX = re.compile(r"_(shiba_dart_srv|tuz_93_kelpie|gc_caravan_t2|haukka)$")
LABEL = {"traun_br0d": "Traun BR0D", "gc_caravan": "GC Caravan"}


def label(mesh: str) -> str:
    n = SUFFIX.sub("", mesh.split("/")[-1].removeprefix("rim_"))
    n = re.sub(r"^ford_f(150_raptor(_02)?|450_limited)_(?=[a-z])", "", n)
    return LABEL.get(n) or " ".join(w.upper() if re.search(r"\d", w) and not w.isdigit() else w.capitalize()
                                    for w in n.split("_"))


def get(d: dict, m: str):
    return d.get("game|" + m) or next((v for k, v in d.items() if k.endswith("|" + m)), None)


def main() -> int:
    paks = wo.find_game()
    with zipfile.ZipFile(paks / "initial.pak") as z:
        files = {n: z.read(n).decode("utf-8", "replace") for n in z.namelist()
                 if re.search(r"classes/(wheels|trucks)/[^/]+\.xml$", n)}
    for f in ORIG.glob("*.xml"):
        files[f.name.replace("__", "/")] = f.read_bytes().decode("utf-8")
    files = {n: wo.clean(x) for n, x in files.items()}
    sets = {wo.stem(n): x for n, x in files.items() if "/wheels/" in n and "<TruckRims" in x}
    lugs, hubs = (json.loads((LIB / f).read_text()) for f in ("lugs.json", "hubs.json"))
    tris = {m: d["tris"] for d in json.loads((LIB / "shapes.json").read_text()) for _, m in d["meshes"]}
    users: dict[str, set] = {}
    kind = {}
    for n, x in files.items():
        m = re.search(r'TruckType="(\w+)"', x)
        if "/trucks/" in n and wo.sets_of(x):
            if not m or m.group(1) not in LUGS_OK:
                print("  other user of", wo.sets_of(x), wo.stem(n), m and m.group(1))
                continue
            kind[wo.stem(n)] = m.group(1)
            for c in wo.sets_of(x):
                users.setdefault(c, set()).add(wo.stem(n))
    src = {}                                       # mesh -> the set its rim entry comes from
    native: dict[str, set] = {}
    for c, x in sorted(sets.items()):
        for m in fit.class_meshes(x)[1]:
            src.setdefault(m, c)
            native.setdefault(m, set()).update(kind[t] for t in users.get(c, ()))
    size = {}
    with zipfile.ZipFile(paks / "shared.pak") as sh:
        low = {n.lower(): n for n in sh.namelist()}

        def blob(m):
            return sh.read(low[("[meshes]/" + m.replace("/", "_")).lower()])
        tyre = fit.class_meshes(sets["wheels_scout2"])[0][0]
        for m in src:
            try:
                f = fit.measure({tyre: blob(tyre)}, {m: blob(m)})
                size[m] = (f.R, f.y_face)
            except (Exception, SystemExit) as e:
                print("  no size:", m, str(e)[:60])
    out = {}
    for c, trucks in sorted(users.items()):
        if c not in sets:
            print("  not a stock set with rims:", c, sorted(trucks))
            continue
        own = [m for m in fit.class_meshes(sets[c])[1] if not NEVER.search(m)]
        same = {(tris.get(m), get(lugs, m)) for m in own}
        shown = {(get(hubs, m) or {}).get(k) for m in own for k in ("front", "rear")}
        dual = any("dual" in str((get(hubs, m) or {}).get("rear")) for m in own)
        rows = []
        for m in sorted(src):
            h, n = get(hubs, m), get(lugs, m)
            if m in own or NEVER.search(m) or m not in size or not h or (tris.get(m), n) in same:
                continue
            if not any(abs(size[m][0] - size[o][0]) < .012 and abs(size[m][1] - size[o][1]) < .035 for o in own if o in size):
                continue
            if not all(h[k] in shown or h[k] in CAPS for k in ("front", "rear")) or ("dual" in h["rear"]) != dual:
                continue
            # 6 lugs on a bigger truck only if the game itself puts that rim on one (not a Scout's 6-lug wheel)
            ok = sorted(t for t in trucks if (n in LUGS_TRUCK.get(t, LUGS_OK[kind[t]])
                                              and (n != 6 or kind[t] in native[m]))
                        or (n in ("hidden", "4 covers") and kind[t] in native[m]))
            if not ok or (c in MOD_TRUCKS_TOO and n == 6):
                continue
            same.add((tris.get(m), n))
            rows.append({"mesh": m, "from": src[m], "name": label(m), "trucks": ok})
        names = {}
        for r in rows:                             # no two rims of a set with one name
            names[r["name"]] = names.get(r["name"], 0) + 1
            if names[r["name"]] > 1:
                r["name"] += f" {names[r['name']]}"
        if rows:
            out[c] = rows
    (HERE / "catalog.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    for c, rows in out.items():
        full = [r for r in rows if set(r["trucks"]) == users[c]]
        print(f"{c:45} +{len(full)}/{len(rows):2} own {len([m for m in fit.class_meshes(sets[c])[1] if not NEVER.search(m)]):2} "
              f"{','.join(sorted(users[c]))[:90]}")
        print("      ", [r["name"] for r in rows])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
