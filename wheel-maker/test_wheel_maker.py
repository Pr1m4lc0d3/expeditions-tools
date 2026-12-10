"""Checks that need neither the game nor Blender: python -m pytest test_wheel_maker.py"""
import json
import struct

import fit
import make_wheels as mw
import profiles

BASE = """<_templates Include="trucks"><TruckTire><Offroad /></TruckTire></_templates>
<TruckWheels Radius="1" Width="0.65">
\t<TruckTires>
\t\t<TruckTire _template="Allterrain" Mesh="wheels/t1" Name="allterrain_1">
\t\t\t<GameData AddonUnlockByObjective="true"><UiDesc UiDesc="d" UiName="A" /></GameData>
\t\t</TruckTire>
\t\t<TruckTire _template="Offroad" Mesh="wheels/t2" Name="offroad_1"><GameData><UiDesc UiDesc="d" UiName="B" /></GameData></TruckTire>
\t\t<TruckTire _template="Offroad" Mesh="wheels/t3" Name="offroad_2"><GameData><UiDesc UiDesc="d" UiName="C" /></GameData></TruckTire>
\t\t<TruckTire _template="Mudtires" Mesh="wheels/t4" Name="mudtires_2"><GameData><UiDesc UiDesc="d" UiName="D" /></GameData></TruckTire>
\t</TruckTires>
\t<TruckRims>
\t\t<TruckRim Mesh="wheels/r1" Name="rim_1"><GameData><UiDesc UiDesc="d" UiName="R" /></GameData></TruckRim>
\t</TruckRims>
</TruckWheels>
"""
TRUCK = """<Truck>
\t<TruckData>
\t\t<CompatibleWheels Scale="0.457" Type="wheels_heavy_single" />
\t\t<CompatibleWheels Scale="0.483" OffsetZ="0.1" Type="wheels_heavy_single" />
\t\t<CompatibleWheels Scale="0.5" Type="other" />
\t</TruckData>
</Truck>
"""


def recipe(tmp_path, **kw):
    d = {"name": "test_rim", "ui": "Test Rim", "base": "wheels_heavy_single", "tyre_prefix": "Test",
         "colours": {"red": ["Red", [200, 0, 0]], "blue": ["Blue", [0, 0, 200]]}}
    d.update(kw)
    p = tmp_path / "r.json"; p.write_text(json.dumps(d))
    return mw.Recipe(p)


def test_tyre_names_follow_templates():
    assert mw.tyre_ui_names(BASE, "Mooneye", None) == {
        "allterrain_1": "Mooneye - All-Terrain", "offroad_1": "Mooneye - Offroad",
        "offroad_2": "Mooneye - Offroad II", "mudtires_2": "Mooneye - Mud"}


def test_wheel_class_swaps_rims_and_unlocks(tmp_path):
    r = recipe(tmp_path)
    x = mw.wheel_class(r, BASE)
    assert "AddonUnlockByObjective" not in x
    assert 'Mesh="wheels/r1"' not in x
    assert x.count("<TruckRim ") == 2 and 'Mesh="wheels/test_rim_red"' in x and 'UiName="Test Rim - Blue"' in x
    assert 'UiName="Test - Offroad II"' in x and mw.balanced(x)


def test_keep_stock_rims(tmp_path):
    x = mw.wheel_class(recipe(tmp_path, keep_stock_rims=True), BASE)
    assert x.count("<TruckRim ") == 3 and 'Mesh="wheels/r1"' in x


def test_truck_patch_round_trip(tmp_path):
    r = recipe(tmp_path)
    x = mw.patch_truck(TRUCK, r, r.name)
    assert x.count('Type="test_rim"') == 2
    assert '<CompatibleWheels Scale="0.483" OffsetZ="0.1" Type="test_rim" />' in x
    assert mw.patch_truck(x, r, r.name) == x            # idempotent
    assert mw.unpatch_truck(x, r) == TRUCK


def test_truck_without_base_class_refused(tmp_path):
    r = recipe(tmp_path, base="nothing_like_it")
    try:
        mw.patch_truck(TRUCK, r, r.name)
    except SystemExit as e:
        assert "nothing_like_it" in str(e)
    else:
        raise AssertionError("expected a refusal")


def test_textures_and_mesh_xml(tmp_path):
    r = recipe(tmp_path)
    t = r.textures()
    assert {"test_rim_paint_red__d", "test_rim_paint_blue__d", "test_rim_trim__sh_d", "test_rim__n_d"} <= set(t)
    xml = r.mesh_xml("red")
    assert xml.startswith('<CombineXMesh Type="Wheel">') and 'Name="test_rim_paint_red"' in xml
    assert xml.count("<Material ") == 3


def test_profile_exact_at_reference_width():
    p = profiles.get("deep_beadlock")
    loop = profiles.resolve(p["points"], 0.535, -0.335, 0.33, p["ref_width"])
    assert loop[3] == (0.982 * 0.535, -0.335 + 0.0, "paint")       # face point, unscaled
    assert loop[-6][1] == 0.33 - 0.030                               # a back point hangs off the inner face


def test_profile_scales_to_narrow_class():
    p = profiles.get("deep_beadlock")
    loop = profiles.resolve(p["points"], 0.5, -0.2, 0.2, p["ref_width"])
    assert min(y for _r, y, _z in loop) >= -0.2 - 1e-9 and max(y for _r, y, _z in loop) <= 0.2 + 1e-9


def blob(lo, hi):
    return struct.pack("<I", 0) + b"\0" * 8 + struct.pack("<6f", *lo, *hi)


def test_check_built_depth():
    f = fit.Fit(base="b", R=0.535, y_back=0.33, bead=-0.31, bulge=-0.37, lip=-0.025, lip_range=(-0.031, -0.013),
                y_face=-0.335, tyres=[], rims=[])
    good = fit.check_built(f, blob((-0.535, -0.535, -0.365), (0.535, 0.535, 0.33)), 0.03)
    assert good["ok"] and abs(good["face"] + 0.335) < 1e-5
    proud = fit.check_built(f, blob((-0.535, -0.535, -0.40), (0.535, 0.535, 0.33)), 0.03)   # yesterday's fault
    assert not proud["ok"]


def test_tyre_names_from_prefixed_templates():
    """11-20 sweep: the Scout's templates are "ScoutAllterrain" etc."""
    x = BASE.replace('_template="Allterrain"', '_template="ScoutAllterrain"').replace(
        '_template="Mudtires"', '_template="ScoutMudtires"')
    names = mw.tyre_ui_names(x, "T", None)
    assert names["allterrain_1"] == "T - All-Terrain" and names["mudtires_2"] == "T - Mud"


def test_stand_words():
    assert mw.stand(-0.025) == "2.5 cm proud" and mw.stand(0.043) == "4.3 cm set in"


def test_fit_reads_front_half_only():
    """11-20 sweep: a rim widest at a hidden back flange (the tayga rims) is sized and faced by its front"""
    import numpy as np
    from types import SimpleNamespace
    ang = np.linspace(0, 2 * np.pi, 16, endpoint=False)
    ring = lambda r, z: np.column_stack([r * np.cos(ang), r * np.sin(ang), np.full(16, z)])
    rim = np.vstack([ring(0.60, -0.61), ring(0.30, -0.30), ring(0.66, 0.59)])      # face edge 0.60, flange 0.66
    tyre = np.vstack([ring(0.58, -0.58), ring(1.0, -0.55), ring(0.58, 0.58), ring(0.8, -0.60)])
    orig = fit.points
    fit.points = lambda b, *_: b
    try:
        f = fit.measure({"t": tyre}, {"r": rim}, "x")
    finally:
        fit.points = orig
    assert abs(f.R - 0.60) < 1e-6 and abs(f.lip - (-0.03)) < 1e-6 and f.y_face < 0


def test_bolt_and_cap_zones(tmp_path):
    r = recipe(tmp_path, bolt_rgb=[200, 180, 110], cap_rgb=[10, 10, 10])
    xml = r.mesh_xml("red")
    assert xml.count("<Material ") == 5 and 'Name="test_rim_bolt"' in xml and 'Name="test_rim_cap"' in xml
    assert {"test_rim_bolt__d", "test_rim_cap__sh_d"} <= set(r.textures()) and r.cap_zone == "cap"
    assert recipe(tmp_path, cap_paint=True).cap_zone == "paint"
    assert recipe(tmp_path).mesh_xml("red").count("<Material ") == 3      # unchanged without them


def test_window_profile_is_closed_and_inside_the_class():
    p = profiles.get("window_beadlock")
    loop = profiles.resolve(p["points"], 0.42, -0.378, 0.389, p["ref_width"])
    assert loop[0][2] == "paint" and all(-0.378 - 1e-9 <= y <= 0.389 + 1e-9 for _r, y, _z in loop)
    assert p["windows"]["r_out"] < 0.77 and p["cap"]["r"] < p["lugs"]["ring"] - p["lugs"]["r"]


def test_lug_count_follows_the_truck(tmp_path):
    import pytest
    win = dict(profile="window_beadlock")
    assert recipe(tmp_path, fits="harvester_scout_800", **win).lugs()[0]["count"] == 5
    assert recipe(tmp_path, fits="cybertruck", **win).lugs()[0]["count"] == 6
    assert recipe(tmp_path, fits="my_f350", lug_pattern=[8, 170], **win).lugs()[0]["count"] == 8
    for bad in (dict(fits="mystery_truck", **win),                                  # never guessed
                dict(fits="harvester_scout_800", pocket={"sides": 6}, **win),       # hub pocket cut for another count
                dict(fits="cybertruck", rim={"kind": "photo", "glb": "x.glb", "lugs": 8})):
        with pytest.raises(SystemExit):
            recipe(tmp_path, **bad).lugs()


def test_hubs_follow_the_axle(tmp_path):
    import pytest
    r = recipe(tmp_path, fits="harvester_scout_800", profile="window_beadlock", cap_rgb=[1, 1, 1], bolt_rgb=[1, 1, 1])
    assert r.hubs == ("lockout", "tapered") and r.zones() == ["bolt", "hub", "chrome", "dial"]     # the cap gives way
    assert 'Name="test_rim_dial"' in r.mesh_xml("red") and "test_rim_chrome__sh_d" in r.textures()
    assert recipe(tmp_path, fits="cybertruck", profile="window_beadlock").hubs is None
    assert recipe(tmp_path, hubs=["tapered", "tapered"]).hubs == ("tapered", "tapered")            # full-time 4x4
    with pytest.raises(SystemExit):
        recipe(tmp_path, hubs=["lockout", "lockout"])
