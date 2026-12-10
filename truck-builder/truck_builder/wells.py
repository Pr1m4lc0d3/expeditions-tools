"""The wheel wells of a generated body, measured wheel by wheel.

Generated models fuse tyres, suspension and well liners into shards with no clean boundary. So each
well is cleared to its measured outline and closed with a clean tub, as a real car has: nothing cut
can show, and the fender lip meets one smooth surface.
"""

from __future__ import annotations

import numpy as np

from . import strip

STEP = 5                 # degrees between outline points
LOW, HIGH = -25, 205     # the arch, measured from the axle: 0 forward, 90 up, 180 back
TUB_IN = 0.50            # how far in from the truck's middle the tub's inner wall sits
TYRE_GAP = 0.06          # liner starts at least this far outside the tyre
BEHIND = 0.02            # the tub sits this far behind the fender edge, so the seam can't be seen
SKIN_GAP = 0.012         # and this far inside the skin


def wheels(p: np.ndarray) -> list[dict]:
    """All four wheels, each measured on its own: centre, tyre radius, side."""
    half = np.abs(p[:, 1]).max()
    axles = strip.find_wheels(p)
    out = []
    for axle, name in zip(axles, "FR"):
        for s, side in ((1, "L"), (-1, "R")):
            w = p[(s * p[:, 1] > 0.5 * half) & (np.abs(p[:, 0] - axle["x"]) < 0.62)]
            bins = np.floor((w[:, 0] - axle["x"]) / 0.02).astype(int)
            lows = np.array([w[bins == b][w[bins == b][:, 2].argmin()] for b in np.unique(bins)])
            edge = lows[(lows[:, 2] > 0.04) & (lows[:, 2] < 0.32)]
            cx, cz, r = strip.fit_circle(edge[:, 0], edge[:, 2])
            out.append({"name": name + side, "side": s, "x": cx, "z": cz, "r": r})
    return out


def polar(p: np.ndarray, w: dict) -> tuple[np.ndarray, np.ndarray]:
    """Radius and angle of every point around this wheel's centre, in the side view"""
    ang = np.degrees(np.arctan2(p[:, 2] - w["z"], p[:, 0] - w["x"]))
    return np.hypot(p[:, 0] - w["x"], p[:, 2] - w["z"]), np.where(ang < -90, ang + 360, ang)


def outline(p: np.ndarray, w: dict) -> dict:
    """The fender opening, measured all the way round, as a list of (angle, radius, skin y): the
    skin tucks in below the flare, so how far out it sits changes with the angle. Also the body's
    lower edge on each side of the arch, where the tub must end. Only the outer skin counts; inner
    surfaces stand further in and would make the outline too small."""
    half = np.abs(p[:, 1]).max()
    near = p[(w["side"] * p[:, 1] > 0.80 * half) & (np.hypot(p[:, 0] - w["x"], p[:, 2] - w["z"]) < w["r"] + 0.45)]
    rad, ang = polar(near, w)
    y = w["side"] * near[:, 1]
    skin = rad > w["r"] + TYRE_GAP
    angles = np.arange(LOW, HIGH + 1, STEP)
    radii, ys = [], []
    for a in angles:
        here = skin & (np.abs(ang - a) < STEP)
        if here.sum() > 12:
            r0 = np.percentile(rad[here], 2)
            radii.append(float(r0))
            ys.append(float(np.median(y[here & (rad < r0 + 0.06)])))
        else:
            radii.append(np.nan)
            ys.append(np.nan)
    radii, ys = np.array(radii), np.array(ys)
    ok = ~np.isnan(radii)
    if ok.sum() < len(radii) * 0.5:
        raise SystemExit(f"could not measure the {w['name']} arch")
    def smooth(v):
        v = np.interp(angles, angles[ok], v[ok])
        padded = np.r_[v[0], v[0], v, v[-1], v[-1]]
        return np.array([np.median(padded[i:i + 5]) for i in range(len(v))])
    radii, ys = smooth(radii), smooth(ys)
    dx = near[:, 0] - w["x"]
    ahead = near[skin & (dx > w["r"] + TYRE_GAP) & (dx < w["r"] + 0.30)]
    behind = near[skin & (dx < -w["r"] - TYRE_GAP) & (dx > -w["r"] - 0.30)]
    return {"arch": [(float(a), float(r) + BEHIND, float(v)) for a, r, v in zip(angles, radii, ys)],
            "low_ahead": float(np.percentile(ahead[:, 2], 8)), "low_behind": float(np.percentile(behind[:, 2], 8))}


def inside_well(p: np.ndarray, w: dict, arch: list) -> np.ndarray:
    """Vertices to clear in this well: the space inside the outline, from the tub's inner wall out
    to just under the skin at that angle, and the tyre itself out to its sidewall. The skin stays."""
    rad, ang = polar(p, w)
    a, r, v = np.array(arch).T
    limit = np.interp(ang, a, r)
    skin = np.interp(ang, a, v)
    below = (ang < LOW) | (ang > HIGH)               # under the arch's ends the well is open to the ground
    limit = np.where(below, np.minimum(r[0], r[-1]), limit)
    y = w["side"] * p[:, 1]
    return ((y > TUB_IN) & (y < skin - SKIN_GAP) & (rad < limit - 0.004)) | (rad < w["r"] + TYRE_GAP - 0.005) & (y > TUB_IN)


def floor_height(p: np.ndarray, wheel_list: list[dict]) -> float:
    """The body floor between the axles: the widest flat surface up from the underside."""
    xf = min(w["x"] for w in wheel_list if w["name"][0] == "F")
    xr = max(w["x"] for w in wheel_list if w["name"][0] == "R")
    q = p[(p[:, 0] > xr + 0.6) & (p[:, 0] < xf - 0.6) & (np.abs(p[:, 1]) < 0.7) & (p[:, 2] < 1.0)]
    h, e = np.histogram(q[:, 2], np.arange(0.1, 1.0, 0.02))
    return float(e[int(np.argmax(h))])


def plan(p: np.ndarray, lab: np.ndarray) -> tuple[np.ndarray, list[dict], dict]:
    """(vertices to remove, tubs to build, report)"""
    wl = wheels(p)
    gone = np.zeros(len(p), bool)
    tubs = []
    for w in wl:
        o = outline(p, w)
        gone |= inside_well(p, w, o["arch"])
        tubs.append({**w, **o, "y_in": TUB_IN, "skin_gap": SKIN_GAP})
    floor = floor_height(p, wl)
    order = np.argsort(lab, kind="stable")
    ends = np.searchsorted(lab[order], np.arange(lab.max() + 2))
    x0, x1 = p[:, 0].min() + 0.45, p[:, 0].max() - 0.55
    taken = 0
    for i in range(lab.max() + 1):
        idx = order[ends[i]:ends[i + 1]]
        q = p[idx]
        if q[:, 2].max() < floor and np.abs(q[:, 1]).max() < 0.72 and q[:, 0].min() > x0 and q[:, 0].max() < x1:
            gone[idx] = True
            taken += 1
    return gone, tubs, {"wheels": [{k: round(w[k], 3) for k in ("x", "z", "r")} for w in wl], "floor": round(floor, 3),
                        "running_gear_pieces": taken, "arch_radius": {t["name"]: [round(min(a[1] for a in t["arch"]), 3), round(max(a[1] for a in t["arch"]), 3)] for t in tubs}}
