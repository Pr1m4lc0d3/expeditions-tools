"""thin_rivers.py -- rivers with DOZENS of nodes, not hundreds; falls as two pieces (11-18).

A generated stream can carry a node every ~2 m (one measured stream: 190 nodes in 189 m, with
37 segments steeper than 40 % inside ONE piece); hand-laid rivers run about 19 m between nodes.

THIN: Douglas-Peucker on the river's long profile and plan together. A node is kept only if
dropping it would move the water line by more than TOL_V vertically, the center line by more
than TOL_H (x width), or the width by more than TOL_W -- i.e. bends, grade breaks and width
changes stay; the rest go. Spacing never exceeds MAX_GAP.
FALLS: a pitch steeper than FALL_GRADE dropping at least FALL_DROP is cut out of the piece:
the upper piece ends at the lip, the lower starts at the foot (Saber's waterfall = two River
overlays). --falls overlap: the upper piece runs OVERLAP m past the lip over the lower one
(remoh667: overlap snaps the higher water down onto the lower). --falls gap: a GAP m
horizontal gap, as measured on vanilla falls (2.6-13.8 m).

    python thin_rivers.py plan  <level> --stream "stream 10" [--falls overlap|gap]
    python thin_rivers.py build <level> --stream "stream 10" --falls overlap   editor closed
    python thin_rivers.py restore <level>
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
from pathlib import Path

import numpy as np

def editor_running() -> bool:
    import subprocess
    return "expeditionseditor" in subprocess.run(["tasklist"], capture_output=True, text=True).stdout.lower()


PRE = Path.home() / "Documents" / "My Games" / "Expeditions" / "Media" / "prebuild"
BK = Path(__file__).parent / "backups" / "thin_rivers"
NODE = re.compile(r'<Node Position="\(([-\d.]+); ([-\d.]+); ([-\d.]+)\)" Width="([-\d.]+)"\s*/>')
TOL_V, TOL_H, TOL_W, MAX_GAP = 0.5, 0.25, 0.25, 30.0
FALL_RUN, FALL_DROP = 4.0, 3.0           # 3 m down within 4 m of travel = a falls
OVERLAP, GAP = 2.0, 4.0


def read(p):
    t = p.read_text(encoding="utf-8")
    n = np.array([[float(v) for v in m] for m in NODE.findall(t)])
    return t, n                                   # columns x, y, z, width


def along(n):
    return np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(n[:, 0]), np.diff(n[:, 2])))])


def dp(n, i0, i1, keep):
    """Douglas-Peucker on (plan, profile, width) with per-axis tolerances."""
    if i1 <= i0 + 1:
        return
    s = along(n)
    a, b = n[i0], n[i1]
    t = (s[i0 + 1:i1] - s[i0]) / max(s[i1] - s[i0], 1e-9)
    lin = a[None, :] + t[:, None] * (b - a)[None, :]
    mid = n[i0 + 1:i1]
    # plan deviation from the chord, vertical deviation from the linear profile, width
    ab = np.array([b[0] - a[0], b[2] - a[2]])
    L = np.hypot(*ab) + 1e-9
    dh = np.abs((mid[:, 0] - a[0]) * ab[1] - (mid[:, 2] - a[2]) * ab[0]) / L
    dv = np.abs(mid[:, 1] - lin[:, 1])
    dw = np.abs(mid[:, 3] - lin[:, 3]) / np.maximum(lin[:, 3], 0.5)
    score = np.maximum.reduce([dh / np.maximum(TOL_H * lin[:, 3], 0.5), dv / TOL_V, dw / TOL_W])
    k = int(np.argmax(score))
    if score[k] > 1.0 or s[i1] - s[i0] > MAX_GAP:
        j = i0 + 1 + (k if score[k] > 1.0 else (i1 - i0) // 2 - 1)
        keep.add(j)
        dp(n, i0, j, keep)
        dp(n, j, i1, keep)


def thin(n):
    keep = {0, len(n) - 1}
    dp(n, 0, len(n) - 1, keep)
    return n[sorted(keep)]


def find_falls(n):
    """[(lip, foot)] where the water drops >= FALL_DROP within FALL_RUN m of travel (a pitch
    of 75 %+): per-segment tests miss falls laid as many small steps."""
    s = along(n)
    y = n[:, 1]
    hot = np.zeros(len(n), bool)
    for i in range(len(n)):
        j = int(np.searchsorted(s, s[i] + FALL_RUN))
        j = min(j, len(n) - 1)
        if j > i and y[i] - y[j] >= FALL_DROP:
            hot[i:j + 1] = True
    out, i = [], 0
    while i < len(n):
        if hot[i]:
            j = i
            while j + 1 < len(n) and hot[j + 1]:
                j += 1
            # trim the run to where it actually falls (first and last steep step)
            seg_g = -np.diff(y[i:j + 1]) / np.maximum(np.diff(s[i:j + 1]), 1e-6)
            st = np.flatnonzero(seg_g > 0.5)
            if len(st):
                out.append((i + int(st[0]), i + int(st[-1]) + 1))
            i = j + 1
        else:
            i += 1
    return out


def pieces(n, mode):
    """Cut the river at each falls; thin each reach; join per mode."""
    falls = find_falls(n)
    cuts, start = [], 0
    for lip, foot in falls:
        cuts.append((start, lip))
        start = foot
    cuts.append((start, len(n) - 1))
    out = []
    for k, (a, b) in enumerate(cuts):
        seg = n[a:b + 1].copy()
        if len(seg) < 2:
            continue
        seg = thin(seg)
        if k < len(cuts) - 1:                      # this reach ends at a lip
            d = seg[-1, [0, 2]] - seg[-2, [0, 2]]
            d = d / (np.hypot(*d) + 1e-9)
            if mode == "overlap":                  # run on past the lip, over the pool below
                ext = seg[-1].copy()
                ext[0] += d[0] * OVERLAP
                ext[2] += d[1] * OVERLAP
                seg = np.vstack([seg, ext])
            else:                                  # stop GAP short of the next reach's start
                pass
        if k > 0 and mode == "gap":                # the lower reach starts GAP after the foot
            d = seg[1, [0, 2]] - seg[0, [0, 2]]
            d = d / (np.hypot(*d) + 1e-9)
            seg[0, 0] += d[0] * min(GAP, 0.4 * np.hypot(*(seg[1, [0, 2]] - seg[0, [0, 2]])))
            seg[0, 2] += d[1] * min(GAP, 0.4 * np.hypot(*(seg[1, [0, 2]] - seg[0, [0, 2]])))
        out.append(seg)
    return out, falls


def xml_for(template, name, n):
    head = template[:template.index("<Node")]
    head = re.sub(r'<SubGroup Name="[^"]*">', f'<SubGroup Name="{name}">', head, count=1)
    body = "".join(f'\t\t<Node Position="({x:.5f}; {y:.5f}; {z:.5f})" Width="{w:.5f}" />\n' for x, y, z, w in n)
    return head.rstrip("\t") + body + "\t</River>\n</SubGroup>\n"


def run(level, streams, mode, write):
    lv = PRE / level
    if write:
        if editor_running():
            raise SystemExit("close the editor first")
        bk = BK / level / time.strftime("%Y%m%d_%H%M%S")
        bk.mkdir(parents=True)
        manifest = dict(saved=[], created=[])
    for st in streams:
        p = lv / "subgroups" / f"River_{st}.xml"
        t, n = read(p)
        ps, falls = pieces(n, mode)
        s = along(n)
        print(f"{st}: {len(n)} nodes over {s[-1]:.0f} m -> {sum(len(q) for q in ps)} nodes in {len(ps)} piece(s); "
              f"falls: {[f'{n[a,1]-n[b,1]:.1f} m at s={s[a]:.0f}' for a, b in falls]}")
        for k, q in enumerate(ps):
            print(f"    piece {k}: {len(q)} nodes, spacing {np.median(np.diff(along(q))) if len(q) > 1 else 0:.1f} m median, "
                  f"Y {q[0,1]:.1f} -> {q[-1,1]:.1f}")
        if not write:
            continue
        shutil.copy2(p, bk / p.name)
        manifest["saved"].append(p.name)
        for k, q in enumerate(ps):
            name = st if k == 0 else f"{st} below falls {k}"
            out = lv / "subgroups" / f"River_{name}.xml"
            if k > 0:
                if out.exists():
                    shutil.copy2(out, bk / out.name)
                    manifest["saved"].append(out.name)
                else:
                    manifest["created"].append(out.name)
            with open(out, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(xml_for(t, name, q))
    if write:
        (bk / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        print("backup", bk)


def restore(level):
    if editor_running():
        raise SystemExit("close the editor first")
    runs = sorted((BK / level).glob("*/manifest.json"))
    if not runs:
        raise SystemExit("no backup")
    sub = PRE / level / "subgroups"
    for r in reversed(runs):                      # newest first: ends at the state before the oldest
        m = json.loads(r.read_text(encoding="utf-8"))
        for f in m["created"]:
            (sub / f).unlink(missing_ok=True)
        for f in m["saved"]:
            shutil.copy2(r.parent / f, sub / f)
        r.rename(r.with_suffix(".restored"))
        print(f"restored {len(m['saved'])}, removed {len(m['created'])} from {r.parent}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["plan", "build", "restore"])
    ap.add_argument("level")
    ap.add_argument("--stream", nargs="+", default=[])
    ap.add_argument("--falls", choices=["overlap", "gap"], default="overlap")
    a = ap.parse_args()
    if a.cmd == "restore":
        restore(a.level)
    else:
        run(a.level, a.stream, a.falls, a.cmd == "build")
    return 0


if __name__ == "__main__":
    sys.exit(main())
