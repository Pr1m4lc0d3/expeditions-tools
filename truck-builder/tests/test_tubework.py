"""Tubeworks: the frame graph, the order table and the approval stamp (spec 2026-11-15, tests section)."""
import json

import numpy as np
import pytest

from truck_builder.tubework import frame, order


def _graph():
    g = frame.Graph()
    g.add("post", [[0, 0, 0], [0, 0, 1]], 0.02)
    g.add("rail", [[0, 0, 1], [1, 0, 1]], 0.02)
    return g


def test_end_buried_in_a_member_is_a_joint():
    g = _graph()
    g.mount("floor", lambda p: p[2] <= 0.0005)
    found, free = frame.joints(g)
    assert ("post", 0, "floor") in found and ("post", 1, "rail") in found and ("rail", 0, "post") in found
    assert free == [("rail", 1, (1.0, 0.0, 1.0))]


def test_free_end_fails_naming_it():
    g = _graph()
    g.mount("floor", lambda p: p[2] <= 0.0005)
    with pytest.raises(ValueError, match="rail end 1"):
        frame.check_free_ends(g)


def test_mount_beats_a_coincident_tube():
    g = frame.Graph()
    g.add("inner", [[0, 0, 1], [0, 0, 0]], 0.02)
    g.add("outer", [[0.1, 0, 1], [0, 0, 0]], 0.02)
    g.mount("plate", lambda p: p[2] <= 0.0005)
    found, free = frame.joints(g)
    assert ("inner", 1, "plate") in found and ("outer", 1, "plate") in found


def test_closed_member_has_no_ends():
    g = frame.Graph()
    g.add("loop", [[0, 0, 0], [1, 0, 0], [0, 1, 0]], 0.01, closed=True)
    assert frame.joints(g) == ([], [])


def test_words_table_and_the_rest():
    found, rest = order.words("A full-length rack, rear legs to the bumper, with chrome unicorns")
    assert {p for p, _k, _f in found} == {"full-length rack", "rear legs to the bumper"}
    assert "unicorns" in rest and "rack" not in rest


def _order(tmp_path):
    o = {"truck": "t", "fit": "fits/x.json", "style": {"family": "espolon"},
         "pieces": [{"kind": "tube_flares", "lines": {"front": {"pts": [[0, 0], [1, 1]], "reach": [[0, 0.1], [1, 0.1]]}}}]}
    p = tmp_path / "o.json"; p.write_text(json.dumps(o))
    return p


def test_check_rejects_unknown_kind_and_style(tmp_path):
    p = _order(tmp_path); o = order.load(p)
    o["pieces"][0]["kind"] = "spoiler"
    with pytest.raises(order.OrderError, match="kind"):
        order.check(o)
    o["pieces"][0]["kind"] = "tube_flares"; o["style"]["family"] = "chrome"
    with pytest.raises(order.OrderError, match="style"):
        order.check(o)


def test_stamp_covers_only_that_geometry(tmp_path):
    p = _order(tmp_path)
    parts = [("steel", np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]]), [(0, 1, 2)])]
    g = order.geometry_hash(parts)
    assert not order.approved(order.load(p), g, "tube_flares")
    order.stamp(p, g, "tube_flares")
    assert order.approved(order.load(p), g, "tube_flares")
    assert not order.approved(order.load(p), g, "roof_rack")          # a stamp covers its own piece only
    moved = [("steel", np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0.001]]), [(0, 1, 2)])]
    assert not order.approved(order.load(p), order.geometry_hash(moved), "tube_flares")
    tiny = [("steel", np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0.00001]]), [(0, 1, 2)])]
    assert order.approved(order.load(p), order.geometry_hash(tiny), "tube_flares")     # under 0.1 mm: the same geometry


# ---- the roof rack designer (pieces/roof_rack.py) ----
from truck_builder.tubework import check
from truck_builder.tubework.pieces import roof_rack as rr


def test_crown_is_the_highest_point_under_the_floor():
    P = np.array([[0.0, 1.70, 0.0], [-1.0, 1.75, 0.2], [-1.0, 1.90, 0.95], [0.5, 1.95, 0.0]])
    assert rr.crown(P, 0.26, -2.3, 0.80) == (1.75, -1.0)       # the 0.95 side point and the x 0.5 nose are outside


def test_rail_at_interpolates_and_refuses_off_the_rail():
    rail = np.array([[0.13, 0.5, 1.63], [-0.61, 0.5, 1.598]])
    y, z = rr.rail_at(rail, 0.04)
    assert y == pytest.approx(0.5) and z == pytest.approx(1.6261, abs=1e-4)
    with pytest.raises(ValueError, match="off the cage rail"):
        rr.rail_at(rail, 0.5)


def test_bumper_edge_reads_the_top_face_corners():
    B = np.array([[-2.30, 0.743, 0.764], [-2.10, 0.743, 0.951], [-2.20, 0.743, 0.721], [-2.0, 0.60, 0.99],
                  [-2.30, 0.743, -0.764]])
    edge, top = rr.bumper_edge(B)
    assert top == pytest.approx(0.743) and edge == [[-2.30, 0.764], [-2.10, 0.951]]


def test_mesh_distance_controls():
    V = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]], float)
    F = [(0, 1, 2), (1, 3, 2)]
    d = check.mesh_distance(np.array([[0.5, 0.5, 0.003], [0.2, 0.2, 0.0], [2.0, 0.5, 0.0]]), V, F)
    assert d == pytest.approx([0.003, 0.0, 1.0], abs=1e-9)
