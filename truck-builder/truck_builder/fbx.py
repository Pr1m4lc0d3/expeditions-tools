"""Post-export edits to the FBX."""

from __future__ import annotations

import struct
from pathlib import Path

from . import paths

paths.setup()


def reroot_fbx(fbx: Path) -> None:
    """Swap the Armature node and the chassis bone in the FBX's parent links: scene > chassis >
    Armature, in place of scene > Armature > chassis. Blender cannot write a bone with no
    Armature node above it; every link is a fixed-size record, so the swap is two number edits."""
    from saber import fbx_read
    ids = {}
    for name, props in fbx_read.records(fbx)[0]:
        if name == "Model" and len(props) >= 3:
            ids[props[1].split(b"\x00")[0].decode()] = props[0]
    arm, top = ids["Armature"], ids["ChassisBone_cdt"]
    link = lambda child, parent: b"S\x02\x00\x00\x00OOL" + struct.pack("<q", child) + b"L" + struct.pack("<q", parent)
    b = fbx.read_bytes()
    for old, new in ((link(arm, 0), link(top, 0)), (link(top, arm), link(arm, top))):
        if b.count(old) != 1:
            raise SystemExit(f"FBX parent link found {b.count(old)} times, expected once")
        b = b.replace(old, new)
    fbx.write_bytes(b)
