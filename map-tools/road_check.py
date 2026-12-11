"""road_check.py -- what is standing on your roads, measured on the road the game really draws.

A road overlay is NOT the straight lines between the nodes you clicked. The nodes are spline
points: the editor and the game draw a smooth curve through them, and that curve can sit many
feet off the straight line (32 ft / 10 m was measured on one highway bend). The road is also as
wide as its class says (DefaultWidth in Media\\classes\\overlays\\<type>.xml), not a guess.
A check that uses straight lines and a guessed width reports props "clear of the road" that are
standing in a lane.

This tool reads every road overlay of a map, builds the true curve and the true width, and
lists every placed model whose pivot is on the road or within --margin of its edge.
It changes nothing.

    python road_check.py <level>                     models on a road or within 3 ft (1 m)
    python road_check.py <level> --margin 2          margin in meters
    python road_check.py <level> --roads             only the road table (length, width, bend)
    python road_check.py <level> --skip fence guard  overlay types to leave out (default)

Columns of the road table: Id, type, nodes, length, class width, and "bend" = the farthest the
true curve sits from the straight line between its nodes.

A model on the list is not always a mistake: bridges, culverts, road signs and blocking rocks
belong there. Read the list; move what does not.

<level> is the map's folder name under Media\\prebuild. --media <folder> points at another
Media folder. Needs numpy.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import numpy as np

FT = 3.28084
MEDIA = Path.home() / "Documents" / "My Games" / "Expeditions" / "Media"
MODEL = re.compile(r'<Model\b[^>]*?Brand="([^"]*)".*?Org="\(([^)]*)\)"', re.S)
NODE = re.compile(r'Position="\(([-\d.eE+]+);\s*([-\d.eE+]+)\)"')


def catmull_rom(pts, step=0.25):
    """Points every `step` meters along the Catmull-Rom curve through the nodes."""
    p = np.array(pts, float)
    p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        n = max(2, int(np.linalg.norm(p2 - p1) / step))
        for t in np.linspace(0, 1, n, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(p[-2])
    return np.array(out)


def chord_distance(curve, pts):
    """Farthest the curve sits from the polyline through the nodes."""
    p = np.array(pts, float)
    best = np.full(len(curve), np.inf)
    for a, b in zip(p[:-1], p[1:]):
        ab = b - a
        L2 = float(ab @ ab) or 1e-9
        t = np.clip(((curve - a) @ ab) / L2, 0, 1)
        best = np.minimum(best, np.linalg.norm(curve - (a + t[:, None] * ab), axis=1))
    return float(best.max())


def class_width(media: Path, typ: str):
    name = typ.split("\\")[0]
    f = media / "classes" / "overlays" / (name + ".xml")
    if not f.is_file():
        return None
    m = re.search(r'DefaultWidth="([\d.]+)"', f.read_text(encoding="utf-8", errors="ignore"))
    return float(m.group(1)) if m else None


def roads(media: Path, level: str, skip):
    out = []
    folder = media / "prebuild" / level / "data" / "Overlay"
    for f in sorted(folder.glob("Overlay_*.xml")):
        t = f.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'Type="([^"]*)"', t)
        typ = m.group(1) if m else "?"
        if any(s in typ.lower() for s in skip):
            continue
        pts = [(float(x), float(z)) for x, z in NODE.findall(t)]
        if len(pts) < 2:
            continue
        curve = catmull_rom(pts)
        length = float(np.linalg.norm(np.diff(curve, axis=0), axis=1).sum())
        out.append({"id": f.stem[8:], "type": typ, "nodes": len(pts), "curve": curve, "length": length,
                    "width": class_width(media, typ), "bend": chord_distance(curve, pts)})
    return out


def models(media: Path, level: str):
    out = []
    for f in sorted((media / "prebuild" / level / "subgroups").glob("Model_*.xml")):
        t = f.read_text(encoding="utf-8", errors="ignore")
        for brand, org in MODEL.findall(t):
            v = [float(x) for x in org.split(";")]
            out.append((f.stem[6:], brand, v[0], v[2]))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Models standing on the true road curve.")
    ap.add_argument("level")
    ap.add_argument("--margin", type=float, default=1.0, help="meters beyond the road edge (default 1)")
    ap.add_argument("--roads", action="store_true", help="print only the road table")
    ap.add_argument("--skip", nargs="*", default=["fence", "guard"], help="overlay types to leave out")
    ap.add_argument("--default-width", type=float, default=6.0,
                    help="meters, used only when a class file has no DefaultWidth (default 6)")
    ap.add_argument("--media", type=Path, default=MEDIA)
    a = ap.parse_args(argv)
    if not (a.media / "prebuild" / a.level).is_dir():
        raise SystemExit(f"no such map: {a.media / 'prebuild' / a.level}")
    rs = roads(a.media, a.level, [s.lower() for s in a.skip])
    print(f"{len(rs)} road overlay(s) in {a.level}")
    print("%-14s %-30s %5s %12s %14s %14s" % ("Id", "type", "nodes", "length", "class width", "bend"))
    for r in rs:
        w = r["width"]
        print("%-14s %-30s %5d %6.0f ft (%4.0f m) %s %5.1f ft (%4.1f m)" % (
            r["id"], r["type"][:30], r["nodes"], r["length"] * FT, r["length"],
            ("%5.1f ft (%4.1f m)" % (w * FT, w)) if w else "  no class width ", r["bend"] * FT, r["bend"]))
    if a.roads:
        return 0
    ms = models(a.media, a.level)
    if not ms:
        print("no placed models found in subgroups")
        return 0
    xy = np.array([[m[2], m[3]] for m in ms])
    hits = []
    for r in rs:
        half = (r["width"] or a.default_width) / 2
        c = r["curve"]
        near = np.where((xy[:, 0] > c[:, 0].min() - 30) & (xy[:, 0] < c[:, 0].max() + 30)
                        & (xy[:, 1] > c[:, 1].min() - 30) & (xy[:, 1] < c[:, 1].max() + 30))[0]
        for i in near:
            d = float(np.linalg.norm(c - xy[i], axis=1).min())
            if d <= half + a.margin:
                hits.append((r["id"], d - half, ms[i]))
    hits.sort(key=lambda h: (h[0], h[1]))
    print(f"\n{len(ms)} placed model(s) read; {len(hits)} on a road or within "
          f"{a.margin * FT:.0f} ft ({a.margin:g} m) of its edge")
    for rid, edge, (group, brand, x, z) in hits:
        where = "ON the road, %.1f ft (%.1f m) inside the edge" % (-edge * FT, -edge) if edge < 0 \
            else "%.1f ft (%.1f m) outside the edge" % (edge * FT, edge)
        print("  road %s  %-32s (%.1f; %.1f)  %s  [group: %s]" % (rid, brand[:32], x, z, where, group))
    return 0


if __name__ == "__main__":
    sys.exit(main())
