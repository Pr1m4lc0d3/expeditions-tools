"""Wheel clash sweep (truck_builder/clash.py): exact room against known shapes, and the XML it reads."""

import numpy as np
import pytest

from truck_builder import clash

XML = '''<Wheels DefaultWheelType="w">
<Wheel Location="front" SteeringAngle="30" Pos="(1.5; 0.5; 1.0)" />
<Wheel Location="front" SteeringAngle="30" RightSide="true" Pos="(1.5; 0.5; 1.0)" />
<Wheel Location="rear" Pos="(-1.5; 0.5; 1.0)" />
</Wheels>
<CompatibleWheels Scale="0.5" Type="w" />
<CompatibleWheels OffsetZ="0.1" RearOffsetZ="0.05" Scale="0.6" Type="w" />'''


def disc_solid():
    """A plain tyre: radius 1, depth -0.25..0.25 tyre units (a cylinder)."""
    a = np.linspace(-0.25, 0.25, 51)
    t = np.linspace(0, 2 * np.pi, 72)
    A, T = np.meshgrid(a, t)
    pts = np.column_stack([np.cos(T).ravel(), np.sin(T).ravel(), -A.ravel()])
    return clash.profile(pts)


def plane(y, x=(0.8, 2.2), z=(0.7, 1.3), n=60):
    X, Z = np.meshgrid(np.linspace(*x, n), np.linspace(*z, n))
    p = np.column_stack([X.ravel(), np.full(X.size, y), Z.ravel()])
    return p, np.array(["body"] * len(p), dtype=object)


def test_reads_wheels_and_sizes():
    ws = clash.wheels(XML)
    assert [(w.location, w.steer) for w in ws] == [("front", 30.0), ("rear", 0.0)]
    assert ws[0].hub.tolist() == [1.5, 0.5, 1.0]
    o = clash.options(XML)
    assert [(x.radius, x.offset["front"], x.offset["rear"]) for x in o] == [(0.5, 0, 0), (0.6, 0.1, 0.05)]


def test_stock_wheel_template():
    ws = clash.wheels('<Wheel _template="FrontWheel" Pos="(1.3; 0.46; 0.82)" /><Wheel>')
    assert ws[0].location == "front" and ws[0].steer == 0


def test_profile_fills_depths_with_no_vertex():
    pts = np.array([[1, 0, 0.0], [0.5, 0, -0.1]])        # radius 1 at depth 0, 0.5 at depth 0.1
    a0, prof = clash.profile(pts)
    assert a0 == 0 and prof[0] == 1 and prof[-1] == 0.5 and (prof > 0).all()


@pytest.mark.parametrize("room", [0.05, -0.02])
def test_room_above_a_flat_panel_is_exact(room):
    w = clash.wheels(XML)[1]                              # rear: no steering
    body = plane(0.5 + 0.5 + room, x=(-2.2, -0.8))        # over the rear hub: hub y + radius + room
    v = clash.sweep(body, w, 1, clash.options(XML)[0], disc_solid())[0.0]
    assert v["bump"] == pytest.approx(room, abs=0.003)


def test_panel_beside_the_tyre_is_not_a_hit():
    w = clash.wheels(XML)[1]
    body = plane(0.9, x=(-2.2, -0.8), z=(1.2, 1.5))       # tyre reaches 0.125 m each side of z 1.0
    v = clash.sweep(body, w, 1, clash.options(XML)[0], disc_solid())[0.0]
    assert v["bump"] == clash.BUMP


def test_steering_swings_the_tyre_into_a_side_panel():
    w = clash.wheels(XML)[0]                              # front, 30 degree lock
    body = plane(0.52, x=(1.85, 1.95), z=(1.2, 1.3))      # just above hub height, ahead and beside the tyre
    r = clash.sweep(body, w, 1, clash.options(XML)[0], disc_solid())
    assert r[0.0]["bump"] == clash.BUMP
    assert min(v["bump"] for v in r.values()) < 0         # some lock puts it inside the tyre


def test_check_fails_inside_and_warns_on_lift_sizes(monkeypatch):
    monkeypatch.setattr(clash, "class_profile", lambda t, paks: disc_solid())
    monkeypatch.setattr(clash, "body_points", lambda mesh, hubs, reach, skip: plane(1.01))
    xml = XML.replace("<Wheels", '<SuspensionSocket MaxWheelRadiusWithoutSuspension="0.5" /><Wheels')
    lines, bad, warn = clash.check(xml, b"", [])
    assert len(lines) == 4
    assert not bad                                        # the 0.5 tyre has 0.01 m, inside nothing
    assert any("only 0.4 in" in x for x in warn)          # but less than the tightest stock truck
    assert any("lift-kit size" in x for x in warn)        # the 0.6 tyre needs the lift: reported, not failed
