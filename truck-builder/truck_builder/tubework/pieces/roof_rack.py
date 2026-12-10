"""The roof rack designer (spec section 4, v1): fullrack.py with its numbers taken from the survey and the order
instead of typed in.

Measured from the truck (the survey's fit file, and the recipe's own cage when the builder made it):
  - bed: the floor tubes' undersides 2.5 cm over the highest point of the top under the floor (spec section 5);
  - front feet: clamp sleeves centred on the cage's side rails at the order's clamp stations (cage_clamp mount);
  - rear legs: onto the rear bumper's top, at a station along its outer edge (legs to_bumper_ends).
Taken from the order (the owner's design, never measured): length and plan shape (front, tail, tip, w0, ws, ww,
flare, kick, drop, lip), clamp stations, the legs' top and elbow, the foot's station, inset and size, wings.
The style gives the tube sizes.

Engine axes for the survey (x forward, y up, z left); fullrack works in export space (x forward, y left, z up).
`design` returns (K for fullrack.build, a report of every measured number and how it was found).
"""
from __future__ import annotations

import numpy as np

CLEAR = 0.025                 # floor tubes over the top (spec section 5, the Espolón's 2.6 cm)
SLAT = 0.008                  # slats lie on the floor tubes (fullrack.build: zf = bed - 0.008 - rc)


def crown(top_P: np.ndarray, x0: float, x1: float, half_w: float) -> tuple[float, float]:
    """the top's highest point under the floor's footprint (engine): (height, x)"""
    m = (top_P[:, 0] <= x0) & (top_P[:, 0] >= x1) & (np.abs(top_P[:, 2]) <= half_w)
    if not m.any():
        raise ValueError("roof rack: no top under the floor's footprint")
    i = int(np.argmax(top_P[m, 1]))
    return float(top_P[m, 1][i]), float(top_P[m, 0][i])


def cage_rail(cage_recipe: dict, name: str = "side") -> np.ndarray:
    """the cage's side rail centre line from the builder's own cage (export space), its straight top run"""
    tube = next(t for t in cage_recipe["tubes"] if t["name"] == name)
    P = np.array([p[:3] for p in tube["path"]], float)
    top = P[:, 2] > P[:, 2].max() - 0.10            # the run along the top, not the legs down to the floor
    return P[top]


def rail_at(rail: np.ndarray, x: float) -> tuple[float, float]:
    """(half-width, height) of the rail's centre at x (export)"""
    o = np.argsort(rail[:, 0])
    if not rail[o, 0][0] - 1e-6 <= x <= rail[o, 0][-1] + 1e-6:
        raise ValueError(f"roof rack: clamp station x {x} is off the cage rail ({rail[o, 0][0]:.3f}..{rail[o, 0][-1]:.3f})")
    return float(np.interp(x, rail[o, 0], rail[o, 1])), float(np.interp(x, rail[o, 0], rail[o, 2]))


def bumper_edge(bumper_P: np.ndarray) -> tuple[list, float]:
    """the rear bumper's top face, left end arm: its outer edge (export x, y) from the outermost-back corner to the
    widest point, and the top's height. The mesh is low-poly: the top is read from its vertices."""
    top = float(bumper_P[:, 1].max())
    T = bumper_P[(bumper_P[:, 1] > top - 0.002) & (bumper_P[:, 2] > 0)]
    a = T[T[:, 0] <= T[:, 0].min() + 0.002]
    a = a[np.argmax(a[:, 2])]
    b = T[T[:, 2] >= T[:, 2].max() - 0.002]
    b = b[np.argmin(b[:, 0])]
    return [[float(a[0]), float(a[2])], [float(b[0]), float(b[2])]], top


def design(piece: dict, style: dict, fit: dict, cage_recipe: dict | None) -> tuple[dict, dict]:
    """(K, report) for fullrack.build from an order's roof_rack piece"""
    sh = piece["shape"]
    rc = style["minor_r"]
    K = {k: sh[k] for k in ("lip", "w0", "ws", "ww", "front", "tail", "tip", "drop") if k in sh}
    K.update({k: tuple(sh[k]) for k in ("flare", "kick") if k in sh})
    K["r"], K["rc"] = style["main_r"], rc
    rep = {}

    # bed: the floor's footprint is from the front bar to the back edge, out to the wings
    h, hx = crown(fit["hardtop_P"], sh["front"], sh["tail"] + 0.06, sh["ww"])
    K["bed"] = round(h + CLEAR + SLAT + 2 * rc, 3)
    rep["bed"] = f"{K['bed']} (top's crown {h:.4f} at x {hx:.3f} + {CLEAR} clear + slat {SLAT} + floor tube {2 * rc})"

    front = piece["front"]
    if front["mount"] != "cage_clamp":
        raise ValueError(f"roof rack: front mount {front['mount']!r} not built yet (cage_clamp only)")
    if cage_recipe is None or "tubes" not in cage_recipe:
        raise ValueError("roof rack: cage_clamp needs the cage's rail; this truck's cage isn't a builder cage")
    rail = cage_rail(cage_recipe)
    feet, ys = [], []
    for x in front["clamps"]:
        y, z = rail_at(rail, x)
        feet.append([x, round(z, 3)]); ys.append(y)
    K["feet"], K["rail_y"] = feet, round(float(np.mean(ys)), 3)
    rep["feet"] = f"{feet} on the cage's side rail (recipe cage, centre line), at half-width {K['rail_y']}"

    rear = piece["rear"]
    if rear["legs"] != "to_bumper_ends":
        raise ValueError(f"roof rack: rear legs {rear['legs']!r} not built yet (to_bumper_ends only)")
    edge, top = bumper_edge(fit["rear_bumper_P"])
    K["legs"] = {"top": rear["top"], "elbow": rear["elbow"]}
    K["foot"] = {"edge": edge, "at": rear["foot_at"], "in": rear["foot_in"], "top": round(top, 3), "size": rear["foot_size"]}
    rep["foot"] = f"on the rear bumper's top {top:.4f}, its end's outer edge {edge} (vertices of the top face)"
    if "posts" in sh:
        K["posts"] = tuple(sh["posts"])
    K["wing"] = piece.get("wings", True)
    return K, rep


def compare(A, B) -> dict:
    """how far apart two builds are: per vertex, matched in build order where the pieces line up"""
    worst, n = 0.0, 0
    for (ca, va, _fa), (cb, vb, _fb) in zip(A, B):
        va, vb = np.asarray(va, float), np.asarray(vb, float)
        if ca != cb or va.shape != vb.shape:
            return {"same_topology": False}
        d = np.linalg.norm(va - vb, axis=1)
        worst = max(worst, float(d.max())); n += len(d)
    return {"same_topology": len(A) == len(B), "verts": n, "max_mm": round(worst * 1000, 2)}


def checks(parts, K: dict, fit: dict) -> dict:
    """spec section 5 for a rack: the floor flat (slat tops within 1 mm), 2.5 cm over the top, 2.5 cm off the body and
    the spare and its carrier. Each result: (pass, worst value in metres, where). The clamps are meant to touch the cage
    and the feet the bumper, so neither is checked against the rack."""
    from .. import check
    V = np.vstack([np.asarray(v, float) for _c, v, _f in parts])
    E = V[:, [0, 2, 1]]                                           # export -> engine
    bed = K["bed"]
    # flat floor: the top of the floor in every 5 cm cell of the bed (the highest vertex under the rails' height)
    fl = V[(V[:, 2] > bed - 0.03) & (V[:, 2] < bed + 0.01) & (V[:, 0] < K["front"] - 0.03) & (V[:, 0] > K["tail"] + 0.10)
           & (np.abs(V[:, 1]) < K["w0"] - 0.02)]
    cells = {}
    for x, y, z in fl:
        k = (int(x // 0.05), int(y // 0.05)); cells[k] = max(cells.get(k, -9.0), z)
    tops = np.array([z for z in cells.values() if z > bed - 0.003])
    out = {"floor_flat": (bool(np.ptp(tops) <= 0.001), float(np.ptp(tops)), f"{len(tops)} 5 cm cells, tops {tops.min():.4f}..{tops.max():.4f}")}
    clamps = np.array([[x, K["rail_y"] * s, z] for x, z in K["feet"] for s in (1, -1)])    # export
    # a front foot: its clamp sleeve and its short leg up to the floor, the column over each clamp (plan within 7 cm,
    # below the floor): mount hardware, held only to "never touches the top"; the floor and rails get the 2.5 cm
    at_clamp = (np.min(np.linalg.norm(V[:, None, :2] - clamps[None, :, :2], axis=2), axis=1) < 0.07) & (V[:, 2] < bed - 0.01)
    for name, key, need in (("over_top", "hardtop", CLEAR), ("off_body", "body", CLEAR),
                            ("off_spare", "spare", CLEAR), ("off_carrier", "carrier", CLEAR)):
        P, F = fit[f"{key}_P"], fit[f"{key}_F"]
        near = E[(E[:, 0] > P[:, 0].min() - 0.1) & (E[:, 0] < P[:, 0].max() + 0.1)]
        if key == "body":                                         # the feet stand on the bumper below the body's tail
            near = near[near[:, 1] > K["foot"]["top"] + 0.06]
        if key == "hardtop":                                      # the clamps hold the cage rail beside the top: own check
            keep = ~at_clamp[(E[:, 0] > P[:, 0].min() - 0.1) & (E[:, 0] < P[:, 0].max() + 0.1)]
            cl = near[~keep]; near = near[keep]
            if len(cl):
                dc = check.mesh_distance(cl, P, F); j = int(dc.argmin())
                out["clamps_off_top"] = (bool(dc[j] >= 0.002), float(dc[j]), f"{tuple(np.round(cl[j], 3))} (clamps and their legs: must not touch)")
        if not len(near):
            out[name] = (True, None, "nothing near"); continue
        if len(F):
            dist, how = check.mesh_distance(near, P, F), ""
        else:                                                     # points only (the spare: its mesh doesn't split)
            from scipy.spatial import cKDTree
            dist, how = cKDTree(P).query(near)[0], " (to its points: no faces in the survey)"
        i = int(dist.argmin())
        out[name] = (bool(dist[i] >= need - 0.0005), float(dist[i]), f"{tuple(np.round(near[i], 3))}{how}")
    return out


def apply(r) -> dict | None:
    """the build's switch (owner 11-17 "Yes, switch it"): a recipe whose fullrack names an order gets the designer's
    numbers merged into r.fullrack before anything reads it, so the rack, its deck, tie-downs, boards and gear all
    agree. Returns the report, or None for a recipe with no order (fullrack.DEFAULTS as before)."""
    import json
    from pathlib import Path
    if not (getattr(r, "fullrack", None) and r.fullrack.get("order")):
        return None
    from .. import order
    root = Path(__file__).resolve().parents[3]
    o = order.load(root / r.fullrack["order"])
    p = order.piece(o, "roof_rack")
    if p is None:
        raise SystemExit(f"roof rack: the order {r.fullrack['order']} has no roof_rack piece")
    fit = np.load((root / o["fit"]).with_suffix(".npz"))
    K, rep = design(p, order.style(o), fit, r.cage)
    r.fullrack.update(K)
    return rep


def geometry(r) -> str:
    from ... import fullrack
    from .. import order
    return order.geometry_hash(fullrack.build(r.fullrack))
