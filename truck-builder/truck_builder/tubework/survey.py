"""Survey: an installed truck measured in truck space, from its own paks.

Engine axes throughout: x forward, y up, z left (the truck XML's own). Reads only: never writes a pak or a save.

    python -m truck_builder.tubework.survey fits/espolon.json      # writes fits/espolon.npz + .report.json

The fit config names the mod folder, which meshes are which part, the wheels, and (for a truck the builder
made) a .blend whose named objects label pieces baked into the body, such as the Espolón's flares.

Placement rules, read from the meshes themselves (11-15, Espolón):
  - the truck mesh's frames hang off ChassisBone_cdt, whose own translation (0, 1, 0) is part of truck
    space: a body vertex in truck space = its frame-local position + the chain of frame translations;
  - an add-on mesh is already in truck space (BoneAddon_cdt at zero, sockets at offset 0 on the chassis
    bone), as the memory note on removable tops says. A socket with an offset moves it by that offset.
"""
from __future__ import annotations

import json
import math
import re
import struct
import sys
from pathlib import Path

import numpy as np

from .. import paths

paths.setup()
from saber.stock_mesh import frame_blocks  # noqa: E402


# ---------- meshes ----------

def frames(blob: bytes) -> dict[str, tuple[int, int, np.ndarray]]:
    """{frame name: (index, parent index, 4x4 local matrix)} for a converted mesh.
    Record: u32, i16 parent, u16 index, u32, u32 name length, name, 16 floats (row-major, translation in row 3)."""
    n = struct.unpack_from("<I", blob, 0)[0]
    geo = blob[4 + n:]
    out = {}
    for m in re.finditer(rb"\x00([A-Za-z_][A-Za-z0-9_.\- ]{1,60})\x00", geo):
        o, name = m.start() + 1, m.group(1).decode()
        if o < 16 or struct.unpack_from("<I", geo, o - 4)[0] != len(name) + 1:
            continue
        M = np.array(struct.unpack_from("<16f", geo, o + len(name) + 1)).reshape(4, 4)
        if not (np.isfinite(M).all() and abs(M[3, 3] - 1) < 1e-3 and np.abs(M).max() < 1e4):
            continue
        _a, parent, index, _b = struct.unpack("<IhHI", geo[o - 16:o - 4])
        out.setdefault(name, (index, parent, M))
    return out


def world_of(fr: dict, name: str) -> np.ndarray:
    """the frame's matrix in mesh space: its own times its parents' (row vectors: p_world = p @ W)"""
    by_index = {i: (nm, p, M) for nm, (i, p, M) in fr.items()}
    W = np.eye(4)
    i, p, M = fr[name]
    seen = set()
    while True:
        W = W @ M
        if p < 0 or p in seen or p not in by_index:
            return W
        seen.add(p)
        _nm, p, M = by_index[p]


def mesh_parts(blob: bytes, skip=("cdt", "case", "driveline")) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """{frame: (points, faces)} in truck space. Collision boxes, the shadow case and the skinned driveline
    (its vertices are in bone space) are left out."""
    fr = frames(blob)
    out = {}
    for name, bl in frame_blocks(blob).items():
        if not bl or any(name.startswith(s) or s in name for s in skip):
            continue
        W = world_of(fr, name) if name in fr else np.eye(4)
        P, F, base = [], [], 0
        for b in bl:
            q = np.c_[b.positions, np.ones(len(b.positions))] @ W
            P.append(q[:, :3]); F.append(b.faces + base); base += len(b.positions)
        out[name] = (np.concatenate(P), np.concatenate(F))
    return out


def read_pak(path: Path) -> dict[str, bytes]:
    import vehicle_pak as vp
    return vp.read_pak(str(path))


# ---------- wheels ----------

def tyre_envelope(hub, radius, half_w, centre_z, up=0.0, steer_deg=0.0, n_round=72, n_steer=9):
    """points on the surface a tyre can reach: a cylinder of `radius` and half width `half_w` round the hub,
    raised by the suspension's full compression `up`, and (front) swung through +-steer_deg about a vertical
    axis through the tyre's centre plane. Both sides are returned, mirrored in z."""
    hx, hy = hub
    q = np.linspace(0, 2 * np.pi, n_round, endpoint=False)
    rows = []
    for w in np.linspace(-half_w, half_w, 7):
        for rr in (radius, radius * 0.8):
            if rr < radius and abs(w) < half_w:
                continue                                  # the inner disc only on the sidewalls
            rows.append(np.c_[rr * np.cos(q), rr * np.sin(q), np.full_like(q, w)])
    base = np.vstack(rows)
    out = []
    angles = np.linspace(-steer_deg, steer_deg, n_steer) if steer_deg else [0.0]
    for a in angles:
        t = math.radians(a)
        x = base[:, 0] * math.cos(t) - base[:, 2] * math.sin(t)
        z = base[:, 0] * math.sin(t) + base[:, 2] * math.cos(t)
        for dy in sorted({0.0, up}):
            out.append(np.c_[hx + x, hy + dy + base[:, 1], centre_z + z])
    P = np.vstack(out)
    return np.vstack([P, P * [1, 1, -1]])


# ---------- the survey ----------

def survey(cfg_path: Path) -> dict:
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    mod = Path(cfg["mod_dir"]).expanduser()
    pak = read_pak(mod / cfg["pak"])
    labelled: dict[str, tuple[np.ndarray, np.ndarray]] = {}

    def add(label, P, F):
        if label in labelled:
            P0, F0 = labelled[label]
            labelled[label] = (np.vstack([P0, P]), np.vstack([F0, F + len(P0)]))
        else:
            labelled[label] = (P, F)

    # the truck mesh: every visible frame, labelled by the config (default: body)
    truck = mesh_parts(pak[f"prebuild/meshes/{cfg['truck_mesh']}"])
    for frame, (P, F) in truck.items():
        add(cfg.get("truck_frames", {}).get(frame, "body"), P, F)
    # add-ons: label -> (mesh, socket offset)
    for label, spec in cfg["addons"].items():
        blob = pak.get(f"prebuild/meshes/{spec['mesh']}")
        if blob is None:
            raise SystemExit(f"{label}: {spec['mesh']} is not in {cfg['pak']}")
        off = np.array(spec.get("offset", (0, 0, 0)), float)
        parts = mesh_parts(blob)
        if not parts:                                  # a mesh frame_blocks can't split (the Espolón's spare):
            from build_bronco_rack_mounts import decode_positions          # points only, no faces
            P = decode_positions(blob)
            if not len(P):
                raise SystemExit(f"{label}: no geometry read from {spec['mesh']}")
            parts = {"points": (P, np.zeros((0, 3), np.int32))}
        for frame, (P, F) in parts.items():
            add(label, P + off, F)

    # pieces baked into the body, labelled from the builder's own .blend (Blender side writes an npz)
    if cfg.get("blend"):
        b = cfg["blend"]
        npz = cfg_path.with_name(cfg_path.stem + "_blend.npz")
        if not npz.exists() or npz.stat().st_mtime < Path(b["file"]).stat().st_mtime:
            _blend_dump(b, npz)
        d = np.load(npz)                               # plain arrays only, no pickle
        for label in d["labels"]:
            add(str(label), d[f"{label}_P"], d[f"{label}_F"])

    # wheels: the biggest tyre the order must clear, at full compression and full lock
    wh = cfg["wheels"]
    env = {}
    for axle, hx in (("front", wh["hub_f_x"]), ("rear", wh["hub_r_x"])):
        env[axle] = tyre_envelope((hx, wh["hub_y"]), wh["radius"], wh["half_width"], wh["centre_z"],
                                  up=wh["up"], steer_deg=wh["steer_deg"] if axle == "front" else 0.0)
    return {"cfg": cfg, "parts": labelled, "envelope": env}


def _blend_dump(b: dict, out: Path) -> None:
    import subprocess
    from saber import gamepaths
    script = Path(__file__).with_name("blend_dump.py")
    spec = out.with_suffix(".spec.json")
    spec.write_text(json.dumps({**b, "out": str(out)}), encoding="utf-8")
    r = subprocess.run([str(gamepaths.blender()), "-b", b["file"], "-P", str(script), "--", str(spec)],
                       capture_output=True, text=True, timeout=900)
    spec.unlink(missing_ok=True)
    if r.returncode or "DUMP OK" not in r.stdout:
        print(r.stdout[-3000:], r.stderr[-2000:])
        raise SystemExit("blend dump failed")


def bounds(P):
    return [np.round(P.min(0), 3).tolist(), np.round(P.max(0), 3).tolist()]


def report(s: dict) -> dict:
    """what the survey found, as numbers to read and check"""
    rep = {"parts": {k: {"verts": int(len(P)), "bounds": bounds(P)} for k, (P, F) in s["parts"].items()}}
    rep["envelope"] = {k: bounds(P) for k, P in s["envelope"].items()}
    return rep


def save(s: dict, out: Path) -> None:
    arrays = {}
    for k, (P, F) in s["parts"].items():
        arrays[f"{k}_P"], arrays[f"{k}_F"] = P.astype(np.float32), F.astype(np.int32)
    for k, P in s["envelope"].items():
        arrays[f"env_{k}"] = P.astype(np.float32)
    arrays["labels"] = np.array(list(s["parts"].keys()))
    np.savez_compressed(out, **arrays)


def main() -> int:
    cfg = Path(sys.argv[1]).resolve()
    s = survey(cfg)
    save(s, cfg.with_suffix(".npz"))
    rep = report(s)
    cfg.with_suffix(".report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    for k, v in rep["parts"].items():
        print(f"  {k:16s} {v['verts']:7d}  {v['bounds'][0]} .. {v['bounds'][1]}")
    for k, v in rep["envelope"].items():
        print(f"  tyre {k:11s}          {v[0]} .. {v[1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
