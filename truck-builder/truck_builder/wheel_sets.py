"""Other mods' wheel and tyre sets on this truck (owner 11-14: the Jeep's Bruiser and Bronco sets on
the Espolon too).

The game files every mod class under its own mod's id, so a truck can only list wheels its own pak
carries: each wheel class, every mesh it names and every texture those meshes name are copied from
the source mod's paks into ours (as Toolkit/build_cj7_wheels.py does for the Jeep).

Size: tyre meshes are built at 1 m radius, so radius = Scale x the class's Radius; each set is
fitted at the recipe's "radius". Offset: each tyre keeps its inner sidewall where the truck's own
tyre's is (owner 11-13 on the Jeep: the Bruiser's own offset sank the wheels inboard), so a wider
tyre moves out by half the extra width.

Recipe "wheel_sets": {"radius": 0.457, "stock_width": 0.65, "stock_offset": 0,
  "mods": [{"dir": ".../mods/3814860", "pak": "fjbruiser_Ultimate.pak", "types": [...],
            "radius": 1.0, "width": 0.73}]}
"""
from __future__ import annotations

import re
from pathlib import Path

MARK = "<!-- other mods' wheel sets (wheel_sets.py) -->"


def lines(W: dict) -> list[tuple[str, float, float]]:
    R, sw, so = W["radius"], W.get("stock_width", 0.65), W.get("stock_offset", 0.0)
    stock = sw * R                               # the truck's own tyre at its default size
    out = []
    for m in W["mods"]:
        sc = round(R / m["radius"], 3)
        off = round(so + (m["width"] * sc - stock) / 2, 3)
        out += [(t, sc, off) for t in m["types"]]
    return out


def patch_truck(xml: str, W: dict) -> str:
    last = xml.rfind("<CompatibleWheels")
    if last < 0:
        raise SystemExit("wheel_sets: no CompatibleWheels in the truck XML")
    at = xml.index("\n", last) + 1
    body = [f"\t\t{MARK}"] + [f'\t\t<CompatibleWheels OffsetZ="{o}" Scale="{s}" Type="{t}" />'
                              for t, s, o in lines(W)]
    return xml[:at] + "\n".join(body) + "\n" + xml[at:]


def copy(W: dict, vp) -> tuple[dict[str, bytes], dict[str, bytes]]:
    """(main pak files, pc pak files) for every listed wheel class"""
    main, pc, missing = {}, {}, []
    for m in W["mods"]:
        d = Path(m["dir"]).expanduser()
        src, spc = vp.read_pak(str(d / m["pak"])), vp.read_pak(str(d / "pc.pak"))
        meshes = set()
        for t in m["types"]:
            k = f"classes/wheels/{t}.xml"
            if k not in src:
                raise SystemExit(f"wheel_sets: {t} is not in {d / m['pak']}")
            main[k] = src[k]
            meshes |= set(re.findall(r'Mesh="([^"]+)"', src[k].decode("utf-8", "replace")))
        for msh in meshes:
            k = "prebuild/meshes/" + msh.replace("/", "_")
            if k not in src:
                missing.append(k); continue
            main[k] = src[k]
            for tex in {x.decode() for x in re.findall(rb"[A-Za-z0-9_./-]+\.tga", src[k])}:
                tk = "prebuild/textures/pct/" + tex[:-4].replace("/", "_") + ".pct"
                if tk in spc:
                    pc[tk] = spc[tk]
                else:
                    missing.append(tk)
    if missing:
        print("   wheel_sets: not in the source mods (the Jeep's copy lacks them too):", sorted(set(missing))[:8])
    return main, pc
