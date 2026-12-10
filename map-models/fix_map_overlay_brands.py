#!/usr/bin/env python3
"""Make custom Media road overlays draw in a packed map: rename their scene brands.

THE SAME ENGINE DEFECT AS fix_map_model_brands.py, MEASURED FOR OVERLAYS 2026-11-01
(RE\\live\\mapmod_tap.py + brand_tap.py, Objectives, highway_2lane):

    registered   highway_2lane_mod_level_objectives.pak   (class read from the map pak)
    looked up    highway_2lane\\Media                      -> "XML| Cant open class
                                                             highway_2lane\\Media: Cant
                                                             open document"

The class is never found, so the road is never drawn; its Flatten has already been
baked into the terrain, so the roadbed shows with no pavement on it.

Two differences from models, both measured, not assumed:
  * an overlay's key keeps the WHOLE archive name (`<x>_mod_level_<map>.pak`); a
    model's is cut at the archive's first "_" (`<x>_level_<map>.pak`);
  * the overlay brand lives in `[scene]/data.stg`, not `data_for_ssl.bin`.

FORMAT of data.stg (read 11-01 from two editor saves of Objectives): a 16-byte
header -- u32 magic 0x013415C1, u32 offset, u32 offset, u32 file size -- then the
overlay brand table as <u16 length incl NUL><text><NUL>. The two offsets moved
between saves and each value occurs exactly once in the file (the header), so a
rename that changes the string's length shifts every header value past it and
nothing else. Everything after the string moves together, so offsets inside
later sections stay valid.

ONLY classes the pak ships are renamed: `<x>\\Media` only when
`classes/overlays/<x>.xml` is a member.

    python fix_map_overlay_brands.py <level>            report only
    python fix_map_overlay_brands.py <level> --apply    rewrite (game must be closed)
"""
from __future__ import annotations

import argparse
import os
import struct
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fix_map_model_brands import pak_path  # noqa: E402
from pak_splice import splice  # noqa: E402

SCENE = "[scene]/data.stg"
MAGIC = 0x013415C1


def overlay_key(stem: str, archive: str) -> str:
    """The key the game registers a map-shipped OVERLAY class under."""
    return f"{stem}_{archive}"


def record(text: str) -> bytes:
    raw = text.encode() + b"\0"
    return struct.pack("<H", len(raw)) + raw


def rewrite(stg: bytes, renames: list[tuple[bytes, bytes]]) -> bytes:
    magic, off_a, off_b, size = struct.unpack_from("<4I", stg, 0)
    if magic != MAGIC or size != len(stg):
        raise SystemExit("data.stg header is not as measured (magic/size); refusing")
    d = bytearray(stg)
    header = [off_a, off_b, size]
    for old, new in renames:
        while True:
            at = d.find(old)
            if at < 0:
                break
            delta = len(new) - len(old)
            d[at:at + len(old)] = new
            header = [v + delta if v > at else v for v in header]
    struct.pack_into("<3I", d, 4, *header)
    if header[2] != len(d):
        raise SystemExit("size bookkeeping went wrong; refusing")
    return bytes(d)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("level")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()

    pak = pak_path(a.level)
    archive = "mod_" + os.path.basename(pak)
    with zipfile.ZipFile(pak) as z:
        names = [n.replace("\\", "/") for n in z.namelist()]
        stems = sorted(n[len("classes/overlays/"):-4] for n in names
                       if n.startswith("classes/overlays/") and n.endswith(".xml"))
        if SCENE not in z.namelist():
            print(f"   {os.path.basename(pak)}: no {SCENE}")
            return 0
        stg = z.read(SCENE)
    print(f"   {os.path.basename(pak)}: {len(stems)} custom overlay class(es), archive '{archive}'")
    renames = []
    for stem in stems:
        old, new = record(f"{stem}\\Media"), record(overlay_key(stem, archive))
        n, done = stg.count(old), stg.count(new)
        if n:
            print(f"      will rename {stem}\\Media -> {overlay_key(stem, archive)}  ({n} in scene)")
            renames.append((old, new))
        elif done:
            print(f"      {stem}: already renamed")
        else:
            print(f"      {stem}: class shipped but not placed in the scene")
    if not renames:
        print("      nothing to do")
        return 0
    if not a.apply:
        print("   report only; pass --apply to write")
        return 0
    splice(pak, SCENE, rewrite(stg, renames))
    print(f"   wrote {len(renames)} overlay brand(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
