"""Lug patterns: a wheel only bolts onto a truck with the same lug count, so every rim is built for its truck.

8 lugs is a 3/4-ton or 1-ton hub, 5 is light 4x4s and older half-tons, 6 is newer half-tons, 10 is heavier trucks.
TRUCKS holds the real truck's pattern (count, bolt circle in mm). A truck that isn't listed is never guessed: look up
the real one (or count the nuts on its stock rim) and add it here, or give the recipe its own "lug_pattern".
"""
from __future__ import annotations

TRUCKS = {
    "harvester_scout_800": (5, 139.7),     # International Scout 800: 5 on 5.5 in
    "cybertruck": (6, 139.7),              # Tesla Cybertruck: 6 x 139.7
    "tuz_16_actaeon": (6, 205),            # the Actaeon is a GAZ-66: 6 x 205
    "don_71": (5, 139.7),                  # Lada Niva
    "khan_lo4f": (5, 139.7),               # UAZ-452 van
    "khan_317_sentinel": (5, 139.7),       # UAZ pickup
    "siro_72": (5, 139.7),                 # ARO 24
    "afim_hornet": (5, 110),               # Fiat Toro
    "cotco_canyon": (5, 139.7),            # no sure counterpart: 5 counted on its stock rim, circle assumed
    "shiba_dart_srv": (6, 139.7),          # Toyota Hilux
    "shiba_overlander": (6, 139.7),        # no exact counterpart; same maker as the Dart
    "ford_f150_raptor": (6, 135),          # the real truck
    "yar_87": (10, 335),                   # counted on its default stock rim, no sure counterpart; circle assumed
    "khan_39_marshall": (5, 139.7),        # UAZ-469
    "tuz_302_capricon": (6, 170),          # GAZelle 4x4
    "tuz_93_kelpie": (6, 205),             # GAZ Vodnik: not confirmed, the maker's other truck pattern
    "traun_br0d": (5, 160),                # Pinzgauer 712
    "ford_f450_limited": (10, 225),        # the real truck
}


# The hub is part of the AXLE: [front, rear]. "lockout" = manual lock-outs, only on a part-time 4x4 that has them;
# a full-time 4x4 takes the REAR hub at both ends (owner 11-23). "tapered" = semi-floating rear, "flange" = full-floating
# rear, None = the design's own centre cap (no hub to see).
HUBS = {
    "harvester_scout_800": ("lockout", "tapered"),
    "cybertruck": (None, None),
    "tuz_16_actaeon": ("tall", "tall"),    # GAZ-66: full-floating, the same hub front and rear, no lock-outs
    "don_71": ("cap", "cap"),              # full-time 4x4
    "afim_hornet": ("cap", "cap"), "cotco_canyon": ("cap", "cap"), "ford_f150_raptor": ("cap", "cap"),
    "khan_317_sentinel": ("cap", "cap"), "siro_72": ("cap", "cap"),   # front hubs not verified: a cap, as on the stock rims
    "khan_lo4f": ("lockout", "flange"),
    "khan_39_marshall": ("lockout", "flange"), "ford_f450_limited": ("lockout", "flange"),
    "tuz_302_capricon": ("flange", "flange"), "traun_br0d": ("cap", "cap"),
    "yar_87": ("tall", "tall"), "tuz_93_kelpie": ("tall", "tall"),
    "shiba_dart_srv": ("lockout", "cap"), "shiba_overlander": ("lockout", "cap"),
}


def hubs(d: dict, target: dict) -> tuple | None:
    """(front, rear) when the truck (or the recipe's "hubs": [front, rear]) shows hubs; None = keep the cap"""
    h = d.get("hubs") or HUBS.get(truck_of(d, target) or "")
    if not h or not any(h):
        return None
    f, r = h
    if not (f and r):
        raise SystemExit('"hubs" needs both: [front, rear], each lockout, tapered, flange, tall or cap')
    if r == "lockout":
        raise SystemExit("a lock-out is a FRONT hub: it can't go on the rear axle")
    return f, r


def truck_of(d: dict, target: dict) -> str | None:
    return d.get("fits") or target.get("truck") or target.get("media_truck")


def pattern(d: dict, target: dict) -> tuple | None:
    if d.get("lug_pattern"):
        n, bc = d["lug_pattern"]
        return int(n), float(bc)
    return TRUCKS.get(truck_of(d, target) or "")


def need(d: dict, target: dict) -> tuple | None:
    """the truck's pattern; refuses a named truck that isn't known; None for a design build with no truck"""
    pat = pattern(d, target)
    truck = truck_of(d, target)
    if pat is None and truck:
        raise SystemExit(f"{truck}: lug pattern unknown. Look up the real truck's and add it to lugs.py, or give the "
                         'recipe "lug_pattern": [count, bolt circle mm]. It is never guessed.')
    return pat


def fitted(d: dict, target: dict, lugs: dict, pocket: dict | None) -> tuple:
    """-> (the lugs this rim gets on its truck, a note)"""
    pat = need(d, target)
    if pat is None:
        return lugs, (f"WARNING: no truck named (\"fits\"): the {lugs['count']} lugs are only the design's")
    n, who, old = pat[0], truck_of(d, target) or "recipe", lugs["count"]
    if old == n:
        return lugs, f"lugs: {n} on {pat[1]:g} mm ({who})"
    if pocket and pocket.get("sides"):
        raise SystemExit(f"{who}: needs {n} lugs, but this design has {old} round a {pocket['sides']}-sided hub pocket "
                         "cut to match them: redesign the pocket for the truck")
    # the first lug stays where it was
    return ({**lugs, "count": n, "phase": lugs.get("phase", 0.0) * n / old},
            f"lugs: the design has {old}, {who} takes {n} on {pat[1]:g} mm -> built with {n}")
