"""Checks a converted truck must pass before it can be packed. Each one is a trap already paid for."""

from __future__ import annotations

import re
import struct
from pathlib import Path

import numpy as np

from . import layout, paths

paths.setup()
from build_bronco_rack_mounts import frame_scales, root_bbox  # noqa: E402


def frame_worlds(blob: bytes) -> dict[str, np.ndarray]:
    """{frame name: world position} of a converted mesh. The builder's own copy (11-13): it lived
    in build_proto_truck.py, which went with Proto Zero."""
    return {k: M[3, :3] for k, (_, M) in frames(blob).items()}


def frames(blob: bytes) -> dict[str, tuple[str | None, np.ndarray]]:
    """{frame name: (parent name, world 4x4)} of a converted mesh. Record: u32, i16 parent, u16 index,
    u32, u32 name length, name, 4x4 floats (row vectors: world point = [p, 1] @ M)."""
    n = struct.unpack_from("<I", blob, 0)[0]
    geo = blob[4 + n:]
    rec = {}
    for m in re.finditer(rb"\x00([A-Za-z_][A-Za-z0-9_.\- ]{1,60})\x00", geo):
        o, name = m.start() + 1, m.group(1).decode()
        if struct.unpack_from("<I", geo, o - 4)[0] != len(name) + 1:
            continue
        parent, idx = struct.unpack_from("<hH", geo, o - 12)
        M = np.array(struct.unpack_from("<16f", geo, o + len(name) + 1)).reshape(4, 4)
        if np.isfinite(M).all() and abs(M[3, 3] - 1) < 1e-3 and idx not in rec:
            rec[idx] = (name, parent, M)

    def world(i):
        name, parent, M = rec[i]
        return M if parent not in rec else M @ world(parent)
    return {rec[i][0]: (rec[rec[i][1]][0] if rec[i][1] in rec else None, world(i)) for i in rec}


def root_frames(blob: bytes) -> list[str]:
    """Names of the frames with no parent (record layout: frame_worlds)."""
    geo = blob[4 + struct.unpack_from("<I", blob, 0)[0]:]
    roots = set()
    for m in re.finditer(rb"\x00([A-Za-z_][A-Za-z0-9_.\- ]{1,60})\x00", geo):
        o, name = m.start() + 1, m.group(1).decode()
        if name.startswith("mesh_"):        # a mesh record: that field is its vertex count, not a parent
            continue
        if struct.unpack_from("<I", geo, o - 4)[0] == len(name) + 1 and struct.unpack_from("<h", geo, o - 12)[0] < 0:
            mat = struct.unpack_from("<16f", geo, o + len(name) + 1)
            if abs(mat[15] - 1) < 1e-3:
                roots.add(name)
    return sorted(roots)


def running_gear(r) -> list[str]:
    """What's wrong under the truck, worked out from the numbers: each part against its axle."""
    bad = []
    if not r.hub_r_x < r.shaft_ra[0] < r.shaft_a[0] < r.hub_f_x:
        bad.append(f"transfer case at x {r.shaft_ra[0]:.2f} to {r.shaft_a[0]:.2f}, not between the axles ({r.hub_r_x}, {r.hub_f_x})")
    for name, x, hub in (("front shaft", r.shaft_b[0], r.hub_f_x), ("rear shaft", r.shaft_rb[0], r.hub_r_x)):
        if abs(x - hub) > 0.5:
            bad.append(f"{name} ends at x {x:.2f}, not at its axle ({hub})")
    for axle, hub in (("F", r.hub_f_x), ("R", r.hub_r_x)):
        for part in ("coil", "shock"):
            if abs(r.coilover[axle][part][0] - hub) > 0.2:
                bad.append(f"{axle} {part} at x {r.coilover[axle][part][0]:.2f}, not at its axle ({hub})")
    if r.coil_z[1] - r.coil_z[0] < 0.18:
        bad.append(f"coil only {r.coil_z[1] - r.coil_z[0]:.2f} long")
    if r.shock_z[1] - r.shock_z[0] < 0.2:
        bad.append(f"shock only {r.shock_z[1] - r.shock_z[0]:.2f} long")
    for x, _, _ in r.cross:
        if not r.tail_x < x < r.nose_x:
            bad.append(f"crossmember at x {x:.2f}, outside the body")
    return bad


def verify(r, out: Path) -> None:
    """One root, the chassis; every frame at scale 1 and where it was built; the right size."""
    blob = out.read_bytes()
    if root_frames(blob) != ["ChassisBone_cdt"]:
        raise SystemExit(f"NOT INSTALLING: root frames {root_frames(blob)}, must be the chassis alone: "
                         "the game cannot build a truck with anything above it (no Armature)")
    worlds = frame_worlds(blob)
    scales = frame_scales(blob)
    problems = running_gear(r)
    missing = {n["name"] for n in layout.nodes(r)} - set(worlds)
    if missing:
        problems.append(f"missing frames {sorted(missing)}")
    off = {n["name"]: round(float(np.abs(worlds[n["name"]] - n["at"]).max()), 3)
           for n in layout.nodes(r) if n["name"] in worlds}
    bad_pos = {k: v for k, v in off.items() if v > 0.002}
    bad_scale = {k: v for k, v in scales.items() if abs(v - 1) > 1e-3}
    rb = root_bbox(blob)
    size = rb[3:] - rb[:3]
    print(f"frames ok: {len(off) - len(bad_pos)}/{len(off)}; header bounds {rb[:3].round(2)} .. {rb[3:].round(2)}")
    if bad_pos:
        problems.append(f"frames away from where they were built {bad_pos}")
    if bad_scale:
        problems.append(f"scaled frames {bad_scale}")
    lim = r.size_limits
    if not (lim["length"][0] < size[0] < lim["length"][1] and lim["width"][0] < size[2] < lim["width"][1]
            and lim["roof"][0] < rb[4] < lim["roof"][1]):
        problems.append(f"overall size {size.round(2)} / roof {rb[4]:.2f} is outside the recipe's size_limits")
    if problems:
        raise SystemExit("NOT INSTALLING: " + "; ".join(problems))


def mesh_has_material(blob: bytes, name: str) -> bool:
    """A converted mesh names its material in the geometry, after the XML header. A Blender mesh
    with no material slots converts cleanly but leaves that name empty (hardtop, 11-06). The
    header lists materials either way, so it proves nothing."""
    n = int.from_bytes(blob[:4], "little")
    return name.encode() + b"\0" in blob[4 + n:]
