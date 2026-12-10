"""Wheel clash sweep: how far each wheel can move up, down and steer before its tyre or rim touches the body.

AnyMachine's lesson (12-06): step every joint through its range and fail on any overlap, instead of the owner
finding a tyre inside a fender in the garage. Everything is measured from game data, nothing assumed:

  body    the converted truck mesh (every visual frame except the skinned driveline, which rides the axles)
  wheels  <Wheel Pos> (hub, model space), SteeringAngle, and every <CompatibleWheels> line: Type, Scale (the
          tyre radius in m) and OffsetZ / RearOffsetZ (pushed outward)
  tyres   the game's own tyre AND rim meshes of each wheel class, in tyre units (Radius 1; axle = mesh Z, the
          outside of the wheel is -Z, wheel-maker/fit.py), turned into one solid of revolution: the largest
          radius at each depth across the class

What the game does with SuspensionMin/Max is NOT used: its direction was found backwards once
(memory suspension-max-direction). So the sweep reports room in metres from <Wheel Pos>, and the gate is
calibrated on Saber's own trucks instead (12-06, all 33 stock trucks in initial.pak, tread band only because
their skinned chassis carries the axles): every one has its tyre clear of the body at Pos, the tightest by
0.06 m (Loadstar 1700, Tatra 805 front). So a tyre or rim inside the body at Pos, at any steering lock, fails;
less room than STOCK_MIN warns. Steering pivots on the hub centre; the real kingpin (SteeringJointOffset) is
not modelled. Add-on meshes (bumpers, fenders, racks) are not in the sweep.

    python -m truck_builder.clash <mod id | truck .pak> [--warn-below 0.06]
"""

from __future__ import annotations

import argparse
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import gates, paths

paths.setup()
from saber import gamepaths  # noqa: E402
from saber.stock_mesh import blocks, frame_blocks  # noqa: E402

MOVING = ("driveline", "driveline_rear")        # visual frames skinned to the axle bones: they travel with the wheels
BUMP, DROOP = 0.30, 0.30       # how far the sweep looks, m
BIN = 0.005                    # tyre profile depth step, tyre units
SAMPLE = 0.01                  # surface sampling, m: big triangles in a wheel well have no vertex near the tyre


@dataclass
class Wheel:
    location: str              # front / rear
    hub: np.ndarray            # model space, the left wheel (z > 0)
    steer: float               # degrees, 0 = fixed


@dataclass
class Option:
    type: str
    radius: float
    offset: dict               # {"front": m outward, "rear": m outward}


def wheels(truck_xml: str) -> list[Wheel]:
    out = []
    for m in re.finditer(r"<Wheel\b[^>]*>", truck_xml):
        t = m.group(0)
        if 'RightSide="true"' in t or "Pos=" not in t:    # mirrors its left wheel / the <Wheels> block itself
            continue
        pos = np.array([float(v) for v in re.search(r'Pos="\(([^)]*)\)"', t).group(1).split(";")])
        steer = re.search(r'SteeringAngle="([\d.]+)"', t)
        loc = re.search(r'Location="(\w+)"', t) or re.search(r'_template="(Front|Rear)', t)   # stock trucks: a template
        out.append(Wheel(loc.group(1).lower(), pos, float(steer.group(1)) if steer else 0.0))
    return out


def options(truck_xml: str) -> list[Option]:
    out = []
    for m in re.finditer(r"<CompatibleWheels\b[^>]*>", truck_xml):
        t = m.group(0)

        def num(k, d=0.0):
            v = re.search(rf'\b{k}="([-\d.]+)"', t)
            return float(v.group(1)) if v else d
        out.append(Option(re.search(r'Type="([^"]+)"', t).group(1), num("Scale"),
                          {"front": num("OffsetZ"), "rear": num("RearOffsetZ", num("OffsetZ"))}))
    return out


def profile(points: np.ndarray) -> tuple[float, np.ndarray]:
    """tyre-unit points -> (depth of bin 0, largest radius per BIN of outward depth). Outward = -mesh Z."""
    a = -points[:, 2]
    r = np.hypot(points[:, 0], points[:, 1])
    a0 = float(a.min())
    k = ((a - a0) / BIN).astype(int)
    prof = np.full(k.max() + 1, -1.0)
    np.maximum.at(prof, k, r)
    have = prof >= 0                                      # depths with no vertex: between two that have one
    prof = np.interp(np.arange(len(prof)), np.flatnonzero(have), prof[have])
    return a0, prof


def class_profile(type_: str, mod_paks: list[Path]) -> tuple[float, np.ndarray]:
    """One solid for a whole wheel class: every tyre and rim it offers, the largest at each depth."""
    xml, extra = None, {}
    for p in mod_paks:                                    # a mod's own class first, with its own meshes
        with zipfile.ZipFile(p) as z:
            hit = [n for n in z.namelist() if n.endswith(f"classes/wheels/{type_}.xml")]
            if hit:
                xml = z.read(hit[0]).decode("utf-8-sig")
                extra = {n: z.read(n) for n in z.namelist() if n.startswith("prebuild/meshes/wheels_")}
                break
    client = Path(gamepaths.game_dir()) / "preload" / "paks" / "client"
    if xml is None:
        with zipfile.ZipFile(client / "initial.pak") as z:
            hit = sorted((n for n in z.namelist() if n.endswith(f"/classes/wheels/{type_}.xml")), key=len)
            if not hit:
                raise SystemExit(f"no wheel class {type_} in the game or the mod")
            xml = z.read(hit[0]).decode("utf-8-sig")
    meshes = dict.fromkeys(re.findall(r'<Truck(?:Tire|Rim)\b[^>]*\bMesh="([^"]+)"', xml))
    pts = []
    with zipfile.ZipFile(client / "shared.pak") as z:
        names = set(z.namelist())
        for m in meshes:
            k = "prebuild/meshes/" + m.replace("/", "_")
            g = "[meshes]/" + m.replace("/", "_")
            blob = extra.get(k) or (z.read(g) if g in names else None)
            bl = blocks(blob) if blob else []
            if bl:                                        # a few stock entries hold no geometry
                pts.append(np.vstack([b.positions for b in bl]))
    if not pts:
        raise SystemExit(f"wheel class {type_}: none of its tyre/rim meshes found")
    return profile(np.vstack(pts))


def body_points(blob: bytes, hubs: np.ndarray, reach: float, skip: tuple = MOVING) -> tuple[np.ndarray, np.ndarray]:
    """(model-space points covering every static visual surface within `reach` of a hub, at least every SAMPLE m;
    the visual frame each point belongs to)"""
    fr = gates.frames(blob)
    rb = gates.root_bbox(blob)

    def outside(lo, hi):
        return max(0.0, float((rb[:3] - lo).max()), float((hi - rb[3:]).max()))
    vis = {n: bl for n, bl in frame_blocks(blob).items() if bl}

    def miss(move: bool) -> float:
        tot = 0.0
        for n, bl in vis.items():
            t = fr[n][1][3, :3] if (move and n in fr) else 0
            bb = np.array([b.bbox for b in bl])
            tot += outside(bb[:, :3].min(axis=0) + t, bb[:, 3:].max(axis=0) + t)
        return tot
    # our rigid meshes are stored in their frame's space, stock skinned meshes already in model space: one
    # choice for the whole truck, whichever sits inside its own bounds (12-06: Tatra 805 raw, Wanderer moved;
    # per frame it was a coin toss for small parts like the glass, which fit either way)
    move = miss(True) < miss(False)
    out, names = [], []
    for name, bl in vis.items():
        if name.startswith(skip) or name.startswith("cdt"):
            continue
        M = fr[name][1] if (move and name in fr) else np.eye(4)
        for b in bl:
            p = b.positions @ M[:3, :3] + M[3, :3]
            tri = p[b.faces]
            c = tri.mean(axis=1)
            edge = np.linalg.norm(tri - np.roll(tri, 1, axis=1), axis=2).max(axis=1)
            d = np.min(np.linalg.norm(c[:, None] - hubs[None], axis=2), axis=1)
            keep = d < reach + edge
            tri, edge = tri[keep], edge[keep]
            out.append(tri.reshape(-1, 3))
            names += [name] * (len(tri) * 3)
            big = edge > SAMPLE
            for t, e in zip(tri[big], edge[big]):           # fill big triangles with a barycentric grid
                n = int(np.ceil(e / SAMPLE))
                i, j = np.mgrid[0:n + 1, 0:n + 1]
                keep = i + j <= n
                u, v = i[keep] / n, j[keep] / n
                out.append(t[0] + u[:, None] * (t[1] - t[0]) + v[:, None] * (t[2] - t[0]))
                names += [name] * int(keep.sum())
    if not out:
        return np.zeros((0, 3)), np.array([], dtype=object)
    return np.vstack(out), np.array(names, dtype=object)


def sweep(body: tuple, w: Wheel, side: int, opt: Option, sol: tuple, tread: float = 0.0) -> dict:
    """Free travel of one wheel with one tyre size, up (bump) and down (droop), at nine steering angles.
    tread > 0: count only points at least that fraction of the tyre's radius from the axle (the band the
    tread sweeps). For stock trucks, whose skinned chassis mesh carries the axles and hubs inside the wheel."""
    a0, prof = sol
    hub = w.hub * np.array([1, 1, side]) + np.array([0, 0, side * opt.offset[w.location]])
    reach = opt.radius * max(np.abs(a0), np.abs(a0 + len(prof) * BIN), 1.05) + max(BUMP, DROOP) + 0.05
    sel = np.linalg.norm(body[0] - hub, axis=1) < reach
    near, label = body[0][sel], body[1][sel]
    res = {}
    for lock in sorted({w.steer * f for f in (-1, -0.75, -0.5, -0.25, 0, 0.25, 0.5, 0.75, 1)}):
        c, s = np.cos(np.radians(lock)), np.sin(np.radians(lock))
        rel = near - hub
        x = c * rel[:, 0] - s * rel[:, 2]                 # into the steered wheel's frame (turn about model y)
        z = s * rel[:, 0] + c * rel[:, 2]
        out_d = side * z                                  # outward depth
        # exact, no stepping: at its depth the solid has radius R, so a point at (x, y) is inside while the
        # hub is within h = sqrt(R^2 - x^2) of y vertically
        k = np.floor((out_d / opt.radius - a0) / BIN).astype(int)
        ok = (k >= 0) & (k < len(prof))
        R = np.where(ok, prof[np.clip(k, 0, len(prof) - 1)], 0) * opt.radius
        hit = ok & (np.abs(x) < R) & (np.hypot(x, rel[:, 1]) >= tread * opt.radius)
        h = np.sqrt(np.maximum(R ** 2 - x ** 2, 0))
        y = rel[:, 1]
        # signed: negative = the tyre already sits that far inside the body at Pos
        above, below = hit & (y > 0), hit & (y <= 0)
        best = {"bump": float(min(BUMP, (y - h)[above].min())) if above.any() else BUMP,
                "droop": float(min(DROOP, -(y + h)[below].max())) if below.any() else DROOP}
        i_up = int(np.argmin(np.where(above, y - h, np.inf))) if above.any() else None
        best["first"] = (label[i_up], near[i_up].round(2).tolist()) if i_up is not None else None
        res[lock] = best
    return res


STOCK_MIN = 0.06   # the least room above the tread at Pos on any of 33 stock trucks (Loadstar, Tatra 805; 12-06)


def check(truck_xml: str, mesh: bytes, mod_paks: list[Path], warn_below: float = STOCK_MIN,
          skip: tuple = MOVING) -> tuple[list[str], list[str], list[str]]:
    """(report lines, problems, warnings). Problem: a tyre or rim already inside the body at Pos, at any lock
    (no stock truck has one). Warning: less up-room than warn_below."""
    ws, opts = wheels(truck_xml), options(truck_xml)
    hubs = np.array([w.hub * [1, 1, s] for w in ws for s in (1, -1)])
    reach = max(o.radius for o in opts) * 1.1 + max(o.offset[k] for o in opts for k in o.offset) + max(BUMP, DROOP) + 0.2
    body = body_points(mesh, hubs, reach, skip)
    lift = re.search(r'MaxWheelRadiusWithoutSuspension="([\d.]+)"', truck_xml)
    lift = float(lift.group(1)) if lift else np.inf      # bigger tyres need the lift kit, which raises the body
    sols, lines, bad, warn = {}, [], [], []
    for opt in opts:
        if opt.type not in sols:
            sols[opt.type] = class_profile(opt.type, mod_paks)
        for w in ws:
            worst = {"bump": BUMP, "droop": DROOP}
            where = None
            for side in (1, -1):
                for lock, v in sweep(body, w, side, opt, sols[opt.type]).items():
                    for k in ("bump", "droop"):
                        if v[k] < worst[k]:
                            worst[k] = v[k]
                            if k == "bump":
                                where = (side, lock, v.get("first"))
            tag = f"{w.location:5s} {opt.type} r {opt.radius:.3f}"
            hit = (f"  first hit: {where[2][0]} at {where[2][1]}, {'left' if where[0] > 0 else 'right'} wheel, "
                   f"lock {where[1]:+.0f}" if where and where[2] and worst["bump"] < BUMP else "")
            lines.append(f"{tag:48s} up {worst['bump'] * 39.37:5.1f} in ({worst['bump']:+.3f} m), "
                         f"down {worst['droop'] * 39.37:5.1f} in{hit}")
            if opt.radius > lift + 1e-6:
                lines[-1] += "  (lift kit only)"
                if worst["bump"] < warn_below:
                    warn.append(f"{tag}: lift-kit size, {worst['bump'] * 39.37:+.1f} in of room before the lift raises "
                                f"the body (how far the lift raises it is not measured){hit}")
            elif worst["bump"] < 0:
                bad.append(f"{tag}: tyre {-worst['bump'] * 39.37:.1f} in inside the body at its set position{hit}")
            elif worst["bump"] < warn_below:
                warn.append(f"{tag}: only {worst['bump'] * 39.37:.1f} in of room above the tyre "
                            f"(tightest stock truck: {STOCK_MIN * 39.37:.1f} in){hit}")
    return lines, bad, warn


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("target", help="an installed mod id, or a truck .pak")
    ap.add_argument("--warn-below", type=float, default=STOCK_MIN, help="m of up-room below which to warn")
    a = ap.parse_args()
    if a.target.isdigit():
        d = Path.home() / "Documents/My Games/Expeditions/base/Mods/.modio/mods" / a.target
        paks = sorted(p for p in d.glob("*.pak") if p.name != "pc.pak")
    else:
        paks = [Path(a.target)]
    for pak in paks:
        with zipfile.ZipFile(pak) as z:
            trucks = [n for n in z.namelist() if re.fullmatch(r"classes/trucks/[^/]+\.xml", n)]
            for t in trucks:
                name = Path(t).stem
                mesh = f"prebuild/meshes/trucks_{name}"
                if mesh not in z.namelist():
                    continue
                print(f"== {name} ({pak.name})")
                lines, bad, warn = check(z.read(t).decode("utf-8-sig"), z.read(mesh), paks, a.warn_below)
                print("\n".join(lines))
                for k, v in (("WARN", warn), ("FAIL", bad)):
                    if v:
                        print(f"{k}:\n  " + "\n  ".join(v))
                print("PASS" if not bad else "FAIL")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
