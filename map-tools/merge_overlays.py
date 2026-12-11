"""merge_overlays.py -- join two road overlays into one.

You drew a road in two pieces (a bridge was going between them, or you stopped and started
again) and now want one road. The editor has no "join" command; this edits the Overlay files.

    python merge_overlays.py <level> list                 every overlay: Id, type, nodes, ends
    python merge_overlays.py <level> plan  <IdA> <IdB>    report only, writes nothing
    python merge_overlays.py <level> write <IdA> <IdB>    the editor must be CLOSED

What it does:
  - The two node lists are joined at their NEAREST ends. No node is moved or added.
  - Road A keeps its file and its Id. Road B's file is removed.
  - Type, Flatten, ApplyOffset and every other setting in the header must match, or it refuses
    (two roads with different settings cannot be one overlay).
  - If one road's end was dragged onto the other road's first leg, the two overlap, and joining
    them as they stand folds the road back on itself. A start node the first road has already
    passed (within 10 ft / 3 m of that leg) is dropped, and the report says so.
  - The file is written with bare LF line endings, as the editor writes them. An overlay file
    with CRLF endings is not loaded.
  - A copy of both files goes to Documents\\My Games\\Expeditions\\tool_backups first.

Read the plan line before writing: it gives the gap the new road spans. A road with
Flatten="true" levels the ground across that gap as well, so look at it in the editor after.

<level> is the map's folder name under Media\\prebuild (level_my_map). --prebuild <folder>
points at another prebuild folder.
"""
from __future__ import annotations

import argparse
import math
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

FT = 3.28084
PREBUILD = Path.home() / "Documents" / "My Games" / "Expeditions" / "Media" / "prebuild"
BACKUPS = Path.home() / "Documents" / "My Games" / "Expeditions" / "tool_backups"
NODE = re.compile(r"^[ \t]*<Node [^\n]*\n", re.M)
POS = re.compile(r'Position="\(([^)]*)\)"')


def editor_running() -> bool:
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq ExpeditionsEditor.exe"],
                             capture_output=True, text=True).stdout
    except OSError:
        return False
    return "expeditionseditor.exe" in out.lower()


def header(text: str) -> str:
    """Everything before the curve, without the Id: the settings two roads must share."""
    return re.sub(r'\s*Id="[^"]*"', "", text.split("<Curve>")[0])


def nodes(text: str) -> list[str]:
    return NODE.findall(text)


def xy(node: str) -> tuple[float, float]:
    a, b = POS.search(node).group(1).split(";")
    return float(a), float(b)


def dist(p, q) -> float:
    return math.hypot(p[0] - q[0], p[1] - q[1])


def join(na: list[str], nb: list[str]):
    """-> (merged node lines, gap in meters, notes). Nearest ends meet; passed start nodes go."""
    pa, pb = [xy(n) for n in na], [xy(n) for n in nb]
    options = {                                   # (first list, second list) for each pair of ends
        "A end -> B start": (na, nb, dist(pa[-1], pb[0])),
        "A end -> B end": (na, nb[::-1], dist(pa[-1], pb[-1])),
        "B end -> A start": (nb, na, dist(pb[-1], pa[0])),
        "B start -> A start": (nb[::-1], na, dist(pb[0], pa[0])),
    }
    how = min(options, key=lambda k: options[k][2])
    first, second, gap = options[how]
    second, notes = list(second), [f"joined {how}"]
    while len(second) > 2:
        e, s0, s1 = xy(first[-1]), xy(second[0]), xy(second[1])
        leg = dist(s0, s1)
        if leg == 0:
            second.pop(0)
            continue
        dx, dz = (s1[0] - s0[0]) / leg, (s1[1] - s0[1]) / leg
        along = (e[0] - s0[0]) * dx + (e[1] - s0[1]) * dz
        off = abs(dx * (e[1] - s0[1]) - dz * (e[0] - s0[0]))
        if along <= 0 or off > 3:
            break
        second.pop(0)
        notes.append("overlap: the first road's end lies %.0f ft (%.1f m) along the second road's "
                     "first leg, %.1f ft (%.1f m) off it; that start node is dropped"
                     % (along * FT, along, off * FT, off))
    return first + second, gap, notes


def overlay_file(folder: Path, oid: str) -> Path:
    f = folder / f"Overlay_{oid}.xml"
    if not f.is_file():
        raise SystemExit(f"no overlay with Id {oid} in {folder}")
    return f


def cmd_list(folder: Path) -> int:
    for f in sorted(folder.glob("Overlay_*.xml")):
        t = f.read_bytes().decode("utf-8")
        ns = nodes(t)
        typ = re.search(r'Type="([^"]*)"', t)
        if not ns:
            continue
        a, b = xy(ns[0]), xy(ns[-1])
        print("%s  %-28s %3d nodes  (%.0f; %.0f) -> (%.0f; %.0f)"
              % (f.stem[8:], typ.group(1) if typ else "?", len(ns), a[0], a[1], b[0], b[1]))
    return 0


def cmd_merge(folder: Path, a: str, b: str, write: bool) -> int:
    if a == b:
        raise SystemExit("give two different Ids")
    if write and editor_running():
        raise SystemExit("REFUSED: the editor is open. Close it first; it would overwrite this on save.")
    fa, fb = overlay_file(folder, a), overlay_file(folder, b)
    ta, tb = fa.read_bytes().decode("utf-8"), fb.read_bytes().decode("utf-8")
    if "<Curve>" not in ta or "<Curve>" not in tb:
        raise SystemExit("one of the files has no <Curve>; not a road overlay")
    if header(ta) != header(tb):
        raise SystemExit("REFUSED: the two roads differ in type or settings; not merged.\n  A: %s\n  B: %s"
                         % (header(ta).strip(), header(tb).strip()))
    na, nb = nodes(ta), nodes(tb)
    if len(na) < 2 or len(nb) < 2:
        raise SystemExit("each road needs at least two nodes")
    merged, gap, notes = join(na, nb)
    for n in notes:
        print(n)
    print("road %s (%d nodes) + road %s (%d nodes) -> one road of %d nodes, Id %s"
          % (a, len(na), b, len(nb), len(merged), a))
    print("the gap it now spans: %.0f ft (%.1f m)" % (gap * FT, gap))
    if not write:
        print("plan only; nothing written")
        return 0
    bk = BACKUPS / f"merge_overlays_{time.strftime('%Y%m%d_%H%M%S')}"
    bk.mkdir(parents=True, exist_ok=True)
    shutil.copy2(fa, bk / fa.name)
    shutil.copy2(fb, bk / fb.name)
    new = ta.split("<Curve>")[0] + "<Curve>\n" + "".join(merged) + "\t</Curve>\n</Overlay>\n"
    new = new.replace("\r\n", "\n")
    with open(fa, "w", encoding="utf-8", newline="") as f:
        f.write(new)
    fb.unlink()
    back = fa.read_bytes()
    ok = back.count(b"<Node ") == len(merged) and b"\r" not in back
    print("written: %s holds %d nodes, CR bytes %d; %s removed. Backup: %s"
          % (fa.name, back.count(b"<Node "), back.count(b"\r"), fb.name, bk))
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Join two road overlays into one.")
    ap.add_argument("level", help="map folder name under Media\\prebuild, e.g. level_my_map")
    ap.add_argument("action", choices=["list", "plan", "write"])
    ap.add_argument("ids", nargs="*", help="the two overlay Ids (plan / write)")
    ap.add_argument("--prebuild", type=Path, default=PREBUILD, help="another prebuild folder")
    args = ap.parse_args(argv)
    folder = args.prebuild / args.level / "data" / "Overlay"
    if not folder.is_dir():
        raise SystemExit(f"no overlay folder: {folder}")
    if args.action == "list":
        return cmd_list(folder)
    if len(args.ids) != 2:
        raise SystemExit("plan and write need two overlay Ids")
    return cmd_merge(folder, args.ids[0], args.ids[1], args.action == "write")


if __name__ == "__main__":
    sys.exit(main())
