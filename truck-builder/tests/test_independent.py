"""independent suspension (recipe "independent", 11-20 Cybertruck): one bone per wheel, four independent axles"""
from pathlib import Path
from types import SimpleNamespace

from truck_builder import layout, truck_xml

TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "alpine_rescue.xml"


def _r(independent):
    return SimpleNamespace(hub_f_x=1.9, hub_r_x=-1.9, hub_y=0.5, track=0.86, independent=independent)


def test_solid_axles_unchanged():
    names = [n["name"] for n in layout.axle_nodes(_r(False))]
    assert names == ["BoneFF", "BoneRack", "BoneRackLeft", "BoneRackRight", "BoneRR"]


def test_one_bone_per_wheel_at_its_centre():
    ns = {n["name"]: n for n in layout.axle_nodes(_r(True))}
    assert ns["BoneAxleL1"]["at"] == [1.9, 0.5, 0.86] and ns["BoneAxleR1"]["at"] == [1.9, 0.5, -0.86]
    assert ns["BoneAxleL2"]["at"] == [-1.9, 0.5, 0.86] and ns["BoneAxleR2"]["at"] == [-1.9, 0.5, -0.86]
    assert "BoneFF" not in ns and "BoneRR" not in ns
    assert ns["BoneRack"]["parent"] == "ChassisBone_cdt"
    # the knuckle bones ride their front wheel's bone and turn at its centre (the Don 71's BoneRackL/R)
    assert ns["BoneRackLeft"]["parent"] == "BoneAxleL1" and ns["BoneRackLeft"]["at"] == [1.9, 0.5, 0.86]
    assert ns["BoneRackRight"]["parent"] == "BoneAxleR1" and ns["BoneRackRight"]["at"] == [1.9, 0.5, -0.86]


def test_xml_four_independent_axles():
    out = truck_xml.independent_axles(TEMPLATE.read_text(encoding="utf-8"))
    assert out.count('IsIndependent="true"') == 4
    assert 'Frame="BoneFF"' not in out and 'Frame="BoneAxleR2"' in out
