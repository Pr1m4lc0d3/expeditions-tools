"""Every build value worked out from a body's measurements.

The relations below are the Wanderer's own, taken from values proven in game and written relative
to what measuring finds: its arches, nose, tail, floor and windscreen. A recipe that sets one of
these keys keeps its own value.
"""

from __future__ import annotations

import numpy as np

# the reference cab the dash and seats were built for, on the Wanderer
REF_WS_FOOT = (2.3199, 1.5745)      # x, height of a point on its window face
REF_CAB_FLOOR = 1.215
REF_CAB_HALF_WIDTH = 1.17
REF_STEER = (1.62, 1.90, 0.60)
REF_COCKPIT = (1.32, 2.32, 0.60)

KEYS = frozenset("""sb arch_rise hub_f_x hub_r_x track floor nose_x tail_x half_width rail_top cross coilover coil_z shock_z
rail_x bumper_r tail shaft_a shaft_b shaft_ra shaft_rb link_pivot_y link_pivot_x nerf ch_zones steer cockpit
cab_dx cab_dz cab_ys glass_fit cdt_body cdt_frame roof_y""".split())


def derive(m: dict, hub_y: float, tyre_max: float, own_bumpers: bool = False, fixed: dict | None = None,
           rail_inset: float = 0.35) -> dict:
    """{recipe key: value}. hub_y is the default tyre radius, tyre_max the largest offered.
    own_bumpers: the body brings them, so the rails stop inside it, with no horns to carry a bumper.
    fixed: the recipe's own hub_f_x, hub_r_x and floor. Everything under the truck hangs off these,
    so they must feed the sums below, not just replace their own keys afterwards."""
    fixed = fixed or {}
    arch_f, arch_r = m["arches"]
    arch_rise = (arch_f["top"] + arch_r["top"]) / 2
    edge = hub_y + tyre_max + 0.06 - arch_rise
    hf, hr = fixed.get("hub_f_x", round(arch_f["x"], 2)), fixed.get("hub_r_x", round(arch_r["x"], 2))
    nose, tail, hw = m["nose_x"], m["tail_x"], m["half_width"]
    floor = fixed.get("floor", m["floor"] + edge)
    mid = (hf + hr) / 2
    top = [(tail + 0.05, floor), (hr + 0.17, floor), (hr + 0.35, floor - 0.078), (hf - 0.47, floor - 0.078),
           (hf - 0.27, floor + 0.004), (nose - 0.25, floor + 0.004), (nose - 0.05, floor - 0.198), (nose + 0.17, floor - 0.198)]
    if own_bumpers:
        # rails end inside the body's own rear bumper, rail_inset ahead of its rearmost point
        top = [(tail + rail_inset, floor), *top[1:5], (hf + 0.50, floor + 0.004)]
    rail = lambda x: float(np.interp(x, [p[0] for p in top], [p[1] for p in top]))
    cross = [(x, rail(x) - 0.11, rail(x) - 0.01) for x in (hr - 0.60, hr - 0.13, mid - 0.62, mid + 0.15, hf - 0.03, hf + 0.27)]
    w = m.get("windscreen")
    glass_fit, cab_dx, cab_dz, cab_ys = None, 0.0, 0.0, 1.0
    if w:
        at = lambda z: w["x_at_0"] + w["dx_dz"] * (z - edge)    # the window face, by height above the ground
        cab_dz = m["cab_floor"] + edge - REF_CAB_FLOOR
        cab_dx = at(REF_WS_FOOT[1] + cab_dz) - REF_WS_FOOT[0]
        cab_ys = m["cab_half_width"] / REF_CAB_HALF_WIDTH
        foot, head = w["foot_z"] + edge, w["head_z"] + edge
        glass_fit = {"foot": [at(foot - 0.1), foot - 0.1], "head": [at(head + 0.1), head + 0.1],
                     "v": [0.07, head - foot + 0.15], "y": [w["y_in"] - 0.01, w["y_out"] + 0.01],
                     "side_y": m["cab_half_width"],
                     "side": [[o["u"][0] - 0.03, o["v"][0] + edge - 0.03, o["u"][1] + 0.03, o["v"][1] + edge + 0.03]
                              for o in m["side_openings"]]}
    moved = lambda p: [p[0] + cab_dx, p[1] + cab_dz, p[2] * cab_ys]
    return {
        "sb": m["scale"], "arch_rise": arch_rise, "hub_f_x": hf, "hub_r_x": hr, "track": round(hw - 0.14, 2),
        "floor": floor, "roof_y": m["roof"] + edge, "nose_x": nose, "tail_x": tail, "half_width": hw, "rail_top": top, "cross": cross,
        "rail_x": [top[0][0], top[-1][0]],
        "coilover": {"F": {"coil": [hf + 0.07, 0.655], "shock": [hf - 0.05, 0.645]},
                     "R": {"coil": [hr - 0.10, 0.65], "shock": [hr + 0.04, 0.645]}},
        "coil_z": [hub_y + 0.09, floor - 0.043], "shock_z": [hub_y + 0.06, floor - 0.043],
        "shaft_a": [mid + 0.20, hub_y + 0.12, 0.0], "shaft_ra": [mid - 0.18, hub_y + 0.12, 0.0],
        "shaft_b": [hf - 0.325, hub_y, 0.0], "shaft_rb": [hr + 0.325, hub_y, 0.0],
        "link_pivot_y": hub_y + 0.16, "link_pivot_x": {"F": mid + 0.30, "R": mid - 0.28},
        "nerf": {"mounts": [mid - 0.15, mid + 0.40], "out": hw + 0.13, "z": hub_y + 0.06, "r": 0.035},
        "bumper_r": [tail + 0.15, tail - 0.09, hub_y + 0.18, hub_y + 0.42, hw + 0.09],
        "tail": [hw - 0.14, hub_y + 0.34],
        "ch_zones": {"mounts": [mid - 0.7, mid - 0.3, mid + 0.1, mid + 0.5]},
        "steer": moved(REF_STEER), "cockpit": moved(REF_COCKPIT),
        "cab_dx": cab_dx, "cab_dz": cab_dz, "cab_ys": cab_ys,
        "glass_fit": glass_fit,
        "cdt_body": [[tail + 0.03, edge + 0.33, -hw - 0.03], [nose - 0.03, m["roof"] + edge - 0.02, hw + 0.03]],
        "cdt_frame": [[tail + 0.05, hub_y + 0.12, -0.65], [nose + 0.17, floor, 0.65]],
    }
