import json
from pathlib import Path

import numpy as np

from truck_builder import rearbody as rb

L = json.loads((Path(__file__).parents[1] / "recipes" / "thunderbird_body.json").read_text())["rear_quarter"]


def test_opening_top_is_the_highest_crossing():
    arch = [(-2.2, 0.0), (-2.3, 0.3), (-2.9, 0.3), (-3.0, 0.0)]
    assert rb.opening_top(arch, -2.6) == 0.3
    assert rb.opening_top(arch, -2.0) == -np.inf


def test_quarter_follows_its_measured_lines():
    S = rb.quarter(L)
    assert S.shape == (40, 96, 3)
    door = np.asarray(L["door_seam"])
    for r in (0, 20, 39):                         # every row starts on the door's shut line
        z = S[r, 0, 2]
        assert abs(S[r, 0, 0] - np.interp(z, door[:, 0], door[:, 1])) < 0.01
    over_wheel = S[0, (S[0, :, 0] < -2.45) & (S[0, :, 0] > -2.75), 2]
    assert over_wheel.min() > 0.25                # the opening's top, not the body's bottom edge
    assert np.all(np.isfinite(S))


def _width_at(sec, z):
    near = sec[np.abs(sec[:, 1] - z) < 0.03]
    return near[:, 0].max()


def test_tail_keeps_full_width_round_the_lamp():
    """blueprint v2 rear view: the side stays ~0.83 m out at the lamp, pinches above it
    and flares to the fin tip; it never draws in round a tube"""
    sec = rb.section(-3.58, L, 40)
    assert _width_at(sec, L["pod"]["z"]) > 0.82
    assert _width_at(sec, 0.375) < _width_at(sec, L["pod"]["z"]) - 0.02


def test_tail_cap_closes_panel_to_bezel():
    S = rb.quarter(L)
    V, F = rb.tail_cap(S, L)
    V = np.asarray(V)
    m = len(S)
    assert np.allclose(V[:m], S[:, -1])           # starts exactly on the panel's rear edge
    P = L["pod"]
    r = np.hypot(V[-m:, 1] - P["y"], V[-m:, 2] - P["z"])
    assert np.allclose(r, L["taillight"]["bezel_r"], atol=1e-6)   # ends on the bezel's circle


def test_tail_cap_never_doubles_back_over_the_fin():
    """rows whose edge lies behind the bezel (the fin) must leave the edge heading in toward the
    lamp, not forward along the fin's own surface (the fold seen 11-08)"""
    S = rb.quarter(L)
    V, F = rb.tail_cap(S, L)
    m = len(S)
    bx = L["taillight"]["bezel_x"]
    for r in range(m):
        c, nxt = V[r], V[m + r]
        if c[0] < bx - 0.02:
            d = nxt - c
            assert np.hypot(d[1], d[2]) > abs(d[0]), r


def test_tail_cap_runs_straight_in_to_the_lamp():
    """each edge point meets the bezel where a line from the lamp's centre through it does, so
    the cap's strips never run back along the panel or cross each other"""
    S = rb.quarter(L)
    V, F = rb.tail_cap(S, L)
    m = len(S)
    P = L["pod"]
    a_edge = np.arctan2(V[:m, 2] - P["z"], V[:m, 1] - P["y"])
    a_ring = np.arctan2(V[-m:, 2] - P["z"], V[-m:, 1] - P["y"])
    assert np.allclose(a_edge, a_ring, atol=np.radians(2))   # within 2 deg of straight in
    assert np.all(np.diff(a_ring) > 0)            # foot round the outside to the deck, in order
