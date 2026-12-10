import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from truck_builder import strip  # noqa: E402

WHEEL = {"kind": "wheel", "x": 1.5, "z": 0.4, "r": 0.5, "y_out": 0.6}


def test_a_piece_wholly_inside_a_wheel_goes():
    assert strip.inside(WHEEL, np.array([[1.5, 0.8, 0.4], [1.7, 0.9, 0.5]]))


def test_a_fender_reaching_outside_the_wheel_stays():
    assert not strip.inside(WHEEL, np.array([[1.5, 0.8, 0.4], [1.5, 0.8, 1.2]]))


def test_a_piece_toward_the_middle_of_the_truck_stays():
    assert not strip.inside(WHEEL, np.array([[1.5, 0.3, 0.4]]))


def test_disc_stops_at_the_body():
    rule = {"kind": "disc", "y": 0.0, "z": 1.2, "r": 0.5, "x_max": -2.1}
    assert strip.inside(rule, np.array([[-2.3, 0.1, 1.2]]))
    assert not strip.inside(rule, np.array([[-2.3, 0.1, 1.2], [-2.0, 0.1, 1.2]]))


def test_select_takes_whole_pieces_only():
    p = np.array([[1.5, 0.8, 0.4], [1.6, 0.8, 0.4], [1.5, 0.8, 0.4], [1.5, 0.8, 1.2]])
    gone, taken = strip.select(p, np.array([0, 0, 1, 1]), [WHEEL])
    assert gone.tolist() == [True, True, False, False] and taken == {0: 1}


def test_truck_space_is_centred_on_the_ground():
    v = np.array([[0.0, -1.0, 0.5], [1.0, 1.0, 1.5]])
    p = strip.to_truck_space(v, 4.0, "-y")
    assert abs(p[:, 0].max() + p[:, 0].min()) < 1e-9 and p[:, 2].min() == 0 and abs(np.ptp(p[:, 0]) - 4) < 1e-9


def test_fit_circle_finds_a_known_circle():
    a = np.linspace(3.5, 5.9, 40)
    cx, cz, r = strip.fit_circle(1.5 + 0.44 * np.cos(a), 0.44 + 0.44 * np.sin(a))
    assert abs(cx - 1.5) < 1e-6 and abs(cz - 0.44) < 1e-6 and abs(r - 0.44) < 1e-6
