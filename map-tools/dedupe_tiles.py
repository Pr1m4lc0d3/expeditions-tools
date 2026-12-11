#!/usr/bin/env python3
"""Remove byte-exact duplicate model placements from data\\<col>_<row>\\Model.xml.

WHY THIS EXISTS SEPARATELY FROM dedupe_models.py

`dedupe_models.py` scans `subgroups\\Model_*.xml` and nothing else. On
Diamondback Divide it reports 10,486 models and zero duplicates - genuinely
clean. Meanwhile the per-tile data held 226 duplicate placements out of 297,
including nine copies of one fog model stacked at a single point, which is why
deleting it in the editor felt endless: each delete peeled one off the stack.

The tile data is what the editor builds from, so a tool that never opens it
cannot see the problem that matters.

WHAT COUNTS AS A DUPLICATE

Byte-exact on the whole `<Model>...</Model>` block after whitespace
normalization: same Brand, Org, Up, Dir, Scale and flags. Two rocks sharing an
origin but rotated differently are composition, not an accident - they are
counted and reported, never removed. The first occurrence survives.

    python dedupe_tiles.py level_diamondback_divide                 # dry run
    python dedupe_tiles.py level_diamondback_divide --apply
    python dedupe_tiles.py level_diamondback_divide --purge-brand sfx_fog_water_dlc5_objective --apply

`--purge-brand` removes EVERY placement of a brand, not just the duplicates.
Use it for a model that should not be on the map at all.
"""

from __future__ import annotations

import argparse
import collections
import glob
import os
import re
import shutil
import subprocess

MEDIA = os.path.join(os.path.expanduser("~"), "Documents", "My Games", "Expeditions", "Media")
BACKUPS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backups")
MODEL = re.compile(r"<Model\b.*?</Model>", re.S)


def editor_running() -> bool:
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq ExpeditionsEditor.exe"],
                         capture_output=True, text=True, errors="replace").stdout
    return "ExpeditionsEditor.exe" in out


def key(block: str) -> str:
    return re.sub(r"\s+", " ", block).strip()


def brand(block: str) -> str:
    m = re.search(r'Brand="([^"]*)"', block)
    return m.group(1) if m else "?"


def process(path: str, purge: set[str], apply: bool):
    text = open(path, encoding="utf-8", errors="replace").read()
    blocks = [m.group(0) for m in MODEL.finditer(text)]
    seen, kept, removed = set(), [], collections.Counter()
    for b in blocks:
        if brand(b) in purge:
            removed[brand(b) + " (purged)"] += 1
            continue
        k = key(b)
        if k in seen:
            removed[brand(b)] += 1
            continue
        seen.add(k)
        kept.append(b)

    if not removed:
        return 0, removed, len(blocks)

    if apply:
        rel = os.path.relpath(path, MEDIA).replace("\\", "_").replace("/", "_")
        os.makedirs(BACKUPS, exist_ok=True)
        shutil.copy2(path, os.path.join(BACKUPS, rel + ".bak"))   # ONE backup, overwritten
        open(path, "w", encoding="utf-8", newline="").write("\n".join(kept) + "\n")
    return sum(removed.values()), removed, len(blocks)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("level")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--purge-brand", action="append", default=[])
    a = ap.parse_args()

    if a.apply and editor_running():
        print("ExpeditionsEditor.exe is RUNNING - it rewrites the tile data on exit,")
        print("so anything written now is undone. Close it first.")
        return 1

    root = os.path.join(MEDIA, "prebuild", a.level.lower(), "data")
    tiles = sorted(glob.glob(os.path.join(root, "*", "Model.xml")))
    if not tiles:
        return print(f"no tile data under {root}") or 2

    purge = set(a.purge_brand)
    total_removed = total_models = 0
    agg = collections.Counter()
    print(f"{len(tiles)} tile(s){'' if a.apply else '   (dry run)'}")
    for p in tiles:
        n, removed, before = process(p, purge, a.apply)
        total_removed += n
        total_models += before
        agg.update(removed)
        if n:
            print(f"   {os.path.basename(os.path.dirname(p)):<8} "
                  f"{before:>4} -> {before - n:<4} (-{n})")
    print(f"\n{total_models} placements, {total_removed} removed, "
          f"{total_models - total_removed} left")
    for b, n in agg.most_common():
        print(f"   {n:>5}  {b}")
    if not a.apply:
        print("\n(dry run - pass --apply to write)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
