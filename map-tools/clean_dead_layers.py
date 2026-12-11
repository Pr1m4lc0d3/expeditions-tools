"""clean_dead_layers.py -- remove plant layers that grow nothing (11-18).

Every dstr_<map>.tga costs the same ~65 MB (4 MB x 16 tiles) whether it holds a forest or
nothing. One map measured in November 2026 carried 21 dead ones (1.37 GB).

DEAD layer  = no pixel above 128 on any tile (plants grow above 128), so it places nothing.
              Removed together with the Distribution entry that names it (Map="<map>").
ORPHAN file = a dstr_<map>.tga no file in the level mentions at all (searched as UTF-8 and
              UTF-16 in every non-image file, with a referenced name as positive control).
A Distribution subgroup left with no entries is removed too.
Backup goes to backups/dead_layers/<level>/<stamp>/ beside this script (outside the editor's
scan); restore puts every file back byte-exact.

    python clean_dead_layers.py plan  <level> [<level> ...]
    python clean_dead_layers.py build <level> [<level> ...]     editor must be closed
    python clean_dead_layers.py restore <level>
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from saber import tga                     # noqa: E402

PRE = Path.home() / "Documents" / "My Games" / "Expeditions" / "Media" / "prebuild"
BK = Path(__file__).parent / "backups" / "dead_layers"
ENTRY = re.compile(r'\n?[ \t]*<Distribution\b[^>]*?Map="([^"]+)"[^>]*?/>', re.S)


def editor_running():
    import subprocess
    return "expeditionseditor" in subprocess.run(["tasklist"], capture_output=True, text=True).stdout.lower()


def analyse(lv: Path):
    files = sorted({Path(f).stem[5:] for f in glob.glob(str(lv / "data" / "*_*" / "dstr_*.tga"))})
    entries = {}
    for x in glob.glob(str(lv / "subgroups" / "*.xml")):
        for m in ENTRY.finditer(open(x, encoding="utf-8").read()):
            entries.setdefault(m.group(1), []).append(x)
    dead = []
    for n in files:
        mx = 0
        for t in glob.glob(str(lv / "data" / "*_*" / f"dstr_{n}.tga")):
            mx = max(mx, int(tga.read(t)[..., 0].max()))
            if mx > 128:
                break
        if mx <= 128:
            dead.append(n)
    hay = [(f, open(f, "rb").read()) for f in glob.glob(str(lv / "**" / "*"), recursive=True)
           if os.path.isfile(f) and not f.endswith((".tga", ".dds", ".png", "_meta"))
           and os.path.getsize(f) < 300e6]
    xml = PRE / f"{lv.name}.xml"
    if xml.exists():
        hay.append((str(xml), xml.read_bytes()))

    def mentioned(name):
        return any(name.encode(e) in b for e in ("utf-8", "utf-16-le") for _, b in hay)

    ctl = next(iter(entries), None)
    if ctl and not mentioned(ctl):
        raise SystemExit(f"{lv.name}: positive control '{ctl}' not found by the search; refusing")
    orphans = [n for n in files if n not in entries and not mentioned(n)]
    unsafe = [n for n in files if n not in entries and n not in orphans and n in dead]
    return dict(files=files, dead=[n for n in dead if n in entries], orphans=orphans,
                left_alone=unsafe, entries=entries)


def tiles(lv, n):
    return sorted(glob.glob(str(lv / "data" / "*_*" / f"dstr_{n}.tga")))


def plan(levels):
    out = {}
    for name in levels:
        lv = PRE / name
        a = analyse(lv)
        gone = a["dead"] + a["orphans"]
        mb = sum(os.path.getsize(f) for n in gone for f in tiles(lv, n)) / 1e6
        print(f"{name}: {len(a['files'])} layers; remove {len(a['dead'])} dead (+entries) and "
              f"{len(a['orphans'])} orphan files = {mb:.0f} MB")
        for n in a["dead"]:
            print(f"    dead    {n}")
        for n in a["orphans"]:
            print(f"    orphan  {n}")
        for n in a["left_alone"]:
            print(f"    LEFT    {n} (no entry, but named elsewhere in the map)")
        out[name] = a
    return out


def build(levels):
    if editor_running():
        raise SystemExit("close the editor first")
    res = plan(levels)
    for name, a in res.items():
        lv = PRE / name
        gone = a["dead"] + a["orphans"]
        if not gone:
            continue
        stamp = time.strftime("%Y%m%d_%H%M%S")
        bk = BK / name / stamp
        saved = []
        xmls = sorted({x for n in a["dead"] for x in a["entries"][n]})
        for f in xmls + [t for n in gone for t in tiles(lv, n)]:
            rel = os.path.relpath(f, lv)
            dst = bk / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dst)
            saved.append(rel)
        removed_xml = []
        for x in xmls:
            text = open(x, encoding="utf-8").read()
            new = ENTRY.sub(lambda m: "" if m.group(1) in a["dead"] else m.group(0), text)
            if not ENTRY.search(new):
                os.remove(x)
                removed_xml.append(os.path.relpath(x, lv))
            else:
                with open(x, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(new)
        for n in gone:
            for t in tiles(lv, n):
                os.remove(t)
        (bk / "manifest.json").write_text(json.dumps(dict(saved=saved, removed_xml=removed_xml,
                                                          dead=a["dead"], orphans=a["orphans"])), encoding="utf-8")
        print(f"{name}: removed {len(gone)} layers, edited {len(xmls) - len(removed_xml)} and removed "
              f"{len(removed_xml)} distribution files; backup {bk}")


def restore(name):
    if editor_running():
        raise SystemExit("close the editor first")
    runs = sorted((BK / name).glob("*/manifest.json"))
    if not runs:
        raise SystemExit(f"no backup for {name}")
    m = json.loads(runs[-1].read_text(encoding="utf-8"))
    for rel in m["saved"]:
        dst = PRE / name / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(runs[-1].parent / rel, dst)
    print(f"restored {len(m['saved'])} files from {runs[-1].parent}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["plan", "build", "restore"])
    ap.add_argument("levels", nargs="+")
    a = ap.parse_args()
    if a.cmd == "restore":
        restore(a.levels[0])
    elif a.cmd == "plan":
        plan(a.levels)
    else:
        build(a.levels)
    return 0


if __name__ == "__main__":
    sys.exit(main())
