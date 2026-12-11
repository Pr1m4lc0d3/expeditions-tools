"""river_report.py -- read a level's water system: rivers, falls and pools.

A water feature is a polyline:

    <River Flow Clean Muddy IsConformRawHM Id>
      <Node Position="(x; y; z)" Width="n" />

Three things make this readable rather than opaque:

  * Y IS EXPLICIT PER NODE, and `IsConformRawHM="false"` means the water does
    NOT follow the raw heightmap. That is how water can sit on hand-composed
    rock instead of on terrain, which is required when the cliff is models.
  * A WATERFALL is not a separate type. It is a river whose node elevations
    drop sharply, and whose WIDTH NECKS AT THE LIP and spreads again at the
    plunge. Geronimo Falls: six nodes flat at y=316, then 314 -> 300 -> 292,
    with width 116 -> 32 -> 21 at the constriction, then back to 54.
  * A POOL is a short flat run: few nodes, constant Y, width bulging in the
    middle and tapering at both ends.

`Clean` and `Muddy` are color keys chosen per feature to match the local rock
("dark"/"brown" in the falls, "clay-orange" in the terrace pools).

    python river_report.py level_diamondback_divide
    python river_report.py level_diamondback_divide --detail "geronimo falls"
"""
from __future__ import annotations

import argparse
import glob
import os
import re

PRE = os.path.join(os.path.expanduser("~"), "Documents", "My Games", "Expeditions", "Media", "prebuild")
RIVER = re.compile(r"<River\b(.*?)</River>", re.S)
NODE = re.compile(r'<Node\s+Position="\(([^)]*)\)"\s+Width="([\d.eE+-]+)"')
ATTR = re.compile(r'(\w+)\s*=\s*"([^"]*)"')


def segments(path):
    t = open(path, encoding="utf-8", errors="replace").read()
    out = []
    for m in RIVER.finditer(t):
        head = dict(ATTR.findall(m.group(1)))
        nodes = []
        for nm in NODE.finditer(m.group(1)):
            x, y, z = (float(v) for v in nm.group(1).split(";"))
            nodes.append((x, y, z, float(nm.group(2))))
        out.append((head, nodes))
    return out


def classify(nodes):
    """fall | pool | stream, from the shape alone."""
    if len(nodes) < 2:
        return "stub"
    ys = [n[1] for n in nodes]
    drop = max(ys) - min(ys)
    span = sum(((nodes[i][0] - nodes[i - 1][0]) ** 2 +
                (nodes[i][2] - nodes[i - 1][2]) ** 2) ** 0.5
               for i in range(1, len(nodes)))
    if drop >= 5 and span and drop / span > 0.15:
        return "FALL"
    if drop < 0.5 and len(nodes) <= 6:
        return "pool"
    return "stream"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("level")
    ap.add_argument("--detail")
    a = ap.parse_args()

    sub = os.path.join(PRE, a.level, "subgroups")
    files = sorted(glob.glob(os.path.join(sub, "River_*.xml")))
    if a.detail:
        files = [f for f in files if a.detail.lower() in os.path.basename(f).lower()]
        for f in files:
            print(os.path.basename(f)[6:-4])
            for i, (head, nodes) in enumerate(segments(f)):
                print(f"  segment {i}: {classify(nodes)}  "
                      f"clean={head.get('Clean')!r} muddy={head.get('Muddy')!r} "
                      f"conformHM={head.get('IsConformRawHM')}")
                for x, y, z, w in nodes:
                    print(f"      y={y:8.2f}  width={w:8.2f}   ({x:.0f}, {z:.0f})")
        return 0

    print(f"{'feature':30s} {'seg':>3} {'nodes':>5} {'drop m':>7} {'width':>13} "
          f"{'kinds':16s} color")
    print("-" * 104)
    tot = 0
    for f in files:
        name = os.path.basename(f)[6:-4]
        segs = segments(f)
        nodes = [n for _, ns in segs for n in ns]
        if not nodes:
            print(f"{name[:30]:30s} {len(segs):>3}     0        -             -  (empty)")
            continue
        ys = [n[1] for n in nodes]
        ws = [n[3] for n in nodes]
        kinds = [classify(ns) for _, ns in segs if ns]
        head = segs[0][0]
        col = f"{head.get('Clean')}/{head.get('Muddy')}"
        tot += len(nodes)
        print(f"{name[:30]:30s} {len(segs):>3} {len(nodes):>5} {max(ys)-min(ys):>7.1f} "
              f"{min(ws):>5.1f}-{max(ws):<7.1f} {','.join(sorted(set(kinds)))[:16]:16s} {col}")
    print(f"\n   {len(files)} features, {tot} nodes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
