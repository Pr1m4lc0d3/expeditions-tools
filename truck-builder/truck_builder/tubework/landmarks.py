"""Landmarks: the body's own lines and the wheel openings, found from a survey (engine axes: x fwd, y up, z left).

These are what a designer lays its tubes from (spec "Belong to the car's lines"). Each comes back as a
polyline in truck space, left side (z > 0); the right side is its mirror.
"""
from __future__ import annotations

import math

import numpy as np


def _smooth(y, n=4):
    y = np.asarray(y, float)
    for _ in range(n):
        y = np.r_[y[0], (y[:-2] + 2 * y[1:-1] + y[2:]) / 4, y[-1]]
    return y


def side_lines(body: np.ndarray, step=0.02, band=0.06):
    """the body's side, seen from the side: for each x, the outermost skin (|z| max) and the heights where
    the side face is. Returns {"belt": the top edge of the outer side face, the fender crown / fin line;
    "sill": its bottom edge; "out": how far out it stands}. Only the outer skin counts: points within `band`
    of the widest |z| at that x."""
    P = body[body[:, 2] > 0]
    xs = np.arange(P[:, 0].min() + 0.05, P[:, 0].max() - 0.05, step)
    rows = []
    for x in xs:
        s = P[np.abs(P[:, 0] - x) < step / 2]
        if len(s) < 20:
            continue
        zmax = s[:, 2].max()
        face = s[s[:, 2] > zmax - band]
        rows.append((x, face[:, 1].max(), face[:, 1].min(), zmax))
    R = np.array(rows)
    # a running median first (door handles, badges and the fin's folds poke single samples out), then smooth
    med = lambda v, k=9: np.array([np.median(v[max(0, i - k // 2):i + k // 2 + 1]) for i in range(len(v))])
    return {"belt": np.c_[R[:, 0], _smooth(med(R[:, 1]), 10), _smooth(med(R[:, 3]), 10)],
            "sill": np.c_[R[:, 0], _smooth(med(R[:, 2]), 10), _smooth(med(R[:, 3]), 10)],
            "out": R[:, [0, 3]]}


def opening(flares: np.ndarray, hub_x: float, hub_y: float, step_deg=5):
    """a wheel opening's inner edge (the flare lip), as (angle from the front, radius, x, y, z) round the hub,
    left side. Angle 0 = straight forward, 90 = up, 180 = straight back."""
    P = flares[(flares[:, 2] > 0) & (np.abs(flares[:, 0] - hub_x) < 1.0)]
    ang = np.degrees(np.arctan2(P[:, 1] - hub_y, P[:, 0] - hub_x))
    rad = np.hypot(P[:, 0] - hub_x, P[:, 1] - hub_y)
    out = []
    for a in range(-30, 211, step_deg):
        s = (np.abs(ang - a) < step_deg / 2)
        if s.sum() < 3:
            continue
        i = np.argmin(np.where(s, rad, 9))
        out.append((a, rad[i], *P[i]))
    return np.array(out)


def tyre_circle(hub_x, hub_y, r, z, n=72):
    q = np.linspace(0, 2 * math.pi, n)
    return np.c_[hub_x + r * np.cos(q), hub_y + r * np.sin(q), np.full(n, z)]
