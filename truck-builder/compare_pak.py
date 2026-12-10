#!/usr/bin/env python3
"""Compare two truck paks member by member.

    python compare_pak.py <baseline.pak> <new.pak>

Identical bytes pass. A converted mesh also passes when its frame tree and mesh record sizes
match, since the converter need not write the same bytes twice. Anything else is listed, and the
exit code is 1.
"""

from __future__ import annotations

import re
import struct
import sys
import zipfile


def read(path: str) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist() if not n.endswith("/")}


def frames(blob: bytes) -> list[tuple]:
    """(index, parent, name, position, mesh count) per frame; mesh records as (name, verts, tris)"""
    geo = blob[4 + struct.unpack_from("<I", blob, 0)[0]:]
    out = []
    for m in re.finditer(rb"\x00([A-Za-z_][A-Za-z0-9_.\- ]{1,60})\x00", geo):
        o, name = m.start() + 1, m.group(1).decode()
        if struct.unpack_from("<I", geo, o - 4)[0] != len(name) + 1:
            continue
        if name.startswith("mesh_"):
            out.append((name, *struct.unpack_from("<II", geo, o - 12)))
            continue
        parent, idx = struct.unpack_from("<hH", geo, o - 12)
        mat = struct.unpack_from("<16f", geo, o + len(name) + 1)
        if abs(mat[15] - 1) < 1e-3:
            out.append((idx, parent, name, tuple(round(v, 4) for v in mat[12:15]),
                        struct.unpack_from("<I", geo, o - 8)[0]))
    return sorted(set(out), key=str)


def compare(a: dict[str, bytes], b: dict[str, bytes]) -> list[str]:
    diffs = [f"only in baseline: {n}" for n in sorted(a.keys() - b.keys())]
    diffs += [f"only in new: {n}" for n in sorted(b.keys() - a.keys())]
    for n in sorted(a.keys() & b.keys()):
        if a[n] == b[n]:
            continue
        if n.startswith("prebuild/meshes/") and frames(a[n]) == frames(b[n]):
            continue
        diffs.append(f"differs: {n} ({len(a[n]):,} B, {len(b[n]):,} B)")
    return diffs


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    a, b = read(sys.argv[1]), read(sys.argv[2])
    diffs = compare(a, b)
    print("\n".join(diffs) if diffs else f"match: {len(a)} members")
    return 1 if diffs else 0


if __name__ == "__main__":
    raise SystemExit(main())
