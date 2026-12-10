"""Lathe profiles: a rim is one profile turned round the axle (lathe_blender.py).

A profile is a list of points walked from the outer edge of the face, round the front to the
centre, then out again along the back. Each point is (r, dy, zone) or (r, dy, zone, "back"):
  r     radius as a fraction of the rim radius R (1.0 = the rim's outer edge)
  dy    depth behind the outer face (tyre units at the reference width; scaled to the class)
  zone  "paint" (takes the rim's colour), "trim" (the bright metal), "back" (dark, unseen)
  back  dy measured from the rim's INNER face instead (the barrel stretches to the class's width)
Consecutive points make one band; a band takes the zone of the point it runs to.

Bolts: `bolts` hex heads on a circle at bolt_ring*R, radius bolt_r*R, standing bolt_h proud of the
face (bolt tops are the rim's outermost points; fit.check_built relies on that).
"""
from __future__ import annotations

PROFILES = {
    # owner 11-17 for the Thunderbird: "chrome eye, painted disk, chrome ring, painted beadlock", deep dish,
    # bulky "like the Abrams". Confirmed in game 11-19 ("looks better") at the fitted depth.
    "deep_beadlock": {
        "ref_width": 0.665,
        "points": [
            # painted beadlock ring: wide, thick, rounded outer edge
            (0.975, 0.072, "paint"), (1.000, 0.050, "paint"), (1.000, 0.016, "paint"),
            (0.982, 0.000, "paint"), (0.835, 0.000, "paint"), (0.800, 0.006, "paint"),
            (0.790, 0.024, "paint"), (0.790, 0.060, "paint"),
            # bright lip rolling over into the deep dish wall
            (0.780, 0.068, "trim"), (0.762, 0.082, "trim"), (0.742, 0.130, "trim"),
            (0.722, 0.210, "trim"), (0.705, 0.275, "trim"), (0.690, 0.300, "trim"),
            # painted disc at the bottom of the dish, bowed slightly out
            (0.672, 0.306, "paint"), (0.600, 0.300, "paint"), (0.480, 0.292, "paint"),
            (0.400, 0.284, "paint"), (0.385, 0.276, "paint"),
            # bright eye: a smooth dome swelling out of the disc
            (0.375, 0.268, "trim"), (0.360, 0.245, "trim"), (0.330, 0.215, "trim"),
            (0.280, 0.185, "trim"), (0.210, 0.160, "trim"), (0.130, 0.144, "trim"),
            (0.050, 0.137, "trim"), (0.000, 0.136, "trim"),
            # back: hub plate, barrel, inner bead flange, back of the beadlock
            (0.000, 0.330, "back"), (0.700, 0.330, "back"), (0.880, 0.340, "back"),
            (0.880, -0.030, "back", "back"), (0.960, -0.012, "back", "back"), (0.960, 0.000, "back", "back"),
            (0.900, 0.000, "back", "back"), (0.900, 0.100, "back"), (0.950, 0.084, "paint"),
        ],
        "bolts": 24, "bolt_ring": 0.900, "bolt_r": 0.034, "bolt_h": 0.030,
    },
    # owner 11-20 (photo of a cast beadlock: Raceline-style, no logo): a flat cast face with nine trapezoid windows,
    # an 8-lug hub with a centre cap, and a wide flat beadlock ring with 36 small bolts. Body = trim (black),
    # ring = paint (one colour per variant), the channel between ring and face is body.
    "window_beadlock": {
        "ref_width": 0.665,
        "points": [
            # beadlock ring: wide, flat, square-edged
            (0.975, 0.060, "paint"), (1.000, 0.042, "paint"), (1.000, 0.012, "paint"), (0.986, 0.000, "paint"),
            (0.812, 0.000, "paint"), (0.800, 0.010, "paint"), (0.800, 0.048, "paint"),
            # the dark channel between ring and face
            (0.790, 0.058, "trim"), (0.778, 0.078, "trim"), (0.770, 0.098, "trim"),
            # flat cast face (the windows are cut through it)
            (0.755, 0.104, "trim"), (0.700, 0.108, "trim"), (0.560, 0.113, "trim"), (0.430, 0.116, "trim"),
            # raised hub pad with the lug nuts, then the centre bore (the cap sits in it)
            (0.400, 0.110, "trim"), (0.385, 0.096, "trim"), (0.250, 0.092, "trim"), (0.205, 0.094, "trim"),
            (0.195, 0.104, "trim"), (0.190, 0.200, "trim"), (0.000, 0.200, "trim"),
            # back: hub plate, back of the face, barrel, inner bead flange, back of the ring
            (0.000, 0.240, "back"), (0.360, 0.240, "back"), (0.400, 0.165, "back"), (0.740, 0.158, "back"),
            (0.790, 0.175, "back"), (0.860, 0.190, "back"),
            (0.860, -0.030, "back", "back"), (0.960, -0.012, "back", "back"), (0.960, 0.000, "back", "back"),
            (0.900, 0.000, "back", "back"), (0.900, 0.075, "back"), (0.950, 0.062, "paint"),
        ],
        "bolts": 36, "bolt_ring": 0.900, "bolt_r": 0.026, "bolt_h": 0.022,
        # windows: r and angles (radians, half-width) at the inner and outer edge; dy0..dy1 = the cutter's depth
        "windows": {"count": 9, "r_in": 0.43, "r_out": 0.73, "a_in": 0.115, "a_out": 0.200,
                    "dy0": 0.06, "dy1": 0.20, "round": 2, "phase": 0.0},
        "lugs": {"count": 8, "ring": 0.30, "r": 0.032, "h": 0.025, "dy": 0.092},
        "cap": {"r": 0.21, "dy_base": 0.15, "dy_lip": 0.088, "dome": 0.035},
    },
    # a plain pressed steel wheel: shallow dish, round hub, painted all over, no beadlock bolts
    "steelie": {
        "ref_width": 0.665,
        "points": [
            (0.985, 0.040, "paint"), (1.000, 0.020, "paint"), (0.990, 0.000, "paint"), (0.940, 0.004, "paint"),
            (0.900, 0.030, "paint"), (0.860, 0.110, "paint"), (0.820, 0.130, "paint"), (0.700, 0.130, "paint"),
            (0.640, 0.105, "paint"), (0.560, 0.100, "paint"), (0.420, 0.110, "paint"), (0.330, 0.125, "paint"),
            (0.300, 0.110, "trim"), (0.250, 0.085, "trim"), (0.150, 0.075, "trim"), (0.000, 0.072, "trim"),
            (0.000, 0.330, "back"), (0.800, 0.330, "back"), (0.900, 0.300, "back"),
            (0.900, -0.030, "back", "back"), (0.980, -0.012, "back", "back"), (0.980, 0.000, "back", "back"),
            (0.920, 0.000, "back", "back"), (0.920, 0.060, "back"), (0.970, 0.050, "paint"),
        ],
        "bolts": 0, "bolt_ring": 0.0, "bolt_r": 0.0, "bolt_h": 0.0,
    },
}


def resolve(points: list, R: float, y_face: float, y_back: float, ref_width: float, scale: str = "width",
            shift: float = 0.0) -> list:
    """shift: added to every point marked "face" (4th field): the spoke face moved deeper into the barrel
    (owner 11-20: "face deep in barrel", the spokes in the middle of the wheel's width)"""
    """profile points -> (r, y, zone) in tyre units; y < 0 = outward. Front depths scale with the class's
    width (y_back - y_face) against the profile's reference width; "back" points hang off y_back."""
    k = R if scale == "R" else (y_back - y_face) / ref_width      # "R": a measured rim, depths in rim radii
    if abs(k - 1.0) < 1e-9:                 # exact at the reference width (keeps rebuilds byte-identical)
        k = 1.0
    out = []
    for p in points:
        r, dy, zone = p[0], p[1], p[2]
        tag = p[3] if len(p) > 3 else ""
        y = (y_back + dy) if tag == "back" else (y_face + dy * k + (shift if tag == "face" else 0.0))
        out.append((r * R, y, zone))
    return out


def get(name_or_dict) -> dict:
    if isinstance(name_or_dict, dict):
        return name_or_dict
    if name_or_dict not in PROFILES:
        raise KeyError(f"no profile {name_or_dict!r}; have {sorted(PROFILES)}")
    return PROFILES[name_or_dict]
