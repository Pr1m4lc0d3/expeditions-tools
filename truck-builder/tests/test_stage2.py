import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from truck_builder import derive, gates, gear, recipe, truck_xml  # noqa: E402

WANDERER = ROOT / "recipes" / "wanderer.json"
TEMPLATE = (ROOT / "templates" / "alpine_rescue.xml").read_text(encoding="utf-8")

# a measurement as the Wanderer's body gives it, rounded
MEASURED = {"scale": 5.0, "nose_x": 2.45, "tail_x": -2.45, "roof": 1.97, "half_width": 1.19, "floor": 0.338, "cab_floor": 0.526,
            "cab_half_width": 1.17, "arches": [{"x": 1.37, "top": 0.526}, {"x": -1.17, "top": 0.487}],
            "windscreen": {"x_at_0": 2.6205, "dx_dz": -0.3363, "foot_z": 1.128, "head_z": 1.748, "y_in": 0.05, "y_out": 1.05},
            "side_openings": [{"u": [1.19, 1.49], "v": [1.148, 1.668]}]}


def test_derive_gives_every_key():
    assert derive.derive(MEASURED, 0.54, 0.58).keys() == derive.KEYS


def test_derive_lands_on_proven_values():
    r = recipe.load(WANDERER)
    d = derive.derive(MEASURED, r.hub_y, r.tyre_max)
    for key in ("floor", "track", "link_pivot_y"):
        assert abs(d[key] - getattr(r, key)) < 0.03, key
    assert abs(d["cab_dx"]) < 0.02 and abs(d["cab_dz"]) < 0.02


def test_extends_drops_measured_keys(tmp_path):
    child = tmp_path / "new.json"
    child.write_text(json.dumps({"extends": str(WANDERER), "name": "new_truck"}))
    r = recipe.load(child)
    assert r.name == "new_truck" and set(r.unmeasured) == set(derive.KEYS)


def test_wanderer_values_leave_the_template_alone():
    r = recipe.load(WANDERER)
    assert truck_xml.fit(TEMPLATE, r) == TEMPLATE


def test_a_recipe_sets_its_own_engine_gearbox_and_sound():
    # 11-07: the Thunderbird inherited the Wanderer's Tatra 805 engine, gearbox and sounds
    r = recipe.load(WANDERER)
    assert r.engine is None and r.gearbox is None and r.sounds is None
    r.engine = {"default": "e_us_scout_800_engine_2", "types": ["e_us_scout_old_harvester_scout_800", "e_scout_light_experimental"]}
    r.gearbox = {"default": "g_scout_800_default", "types": ["gearboxes_scouts_harvester_scout_800"]}
    r.sounds = {"EngineIdle": "trucks/harvester_scout_800/harvester_scout_800_idle",
                "EngineIdle_2d": "trucks/harvester_scout_800/harvester_scout_800_idle_2d", "Reverse": ""}
    xml = truck_xml.fit(TEMPLATE, r)
    assert '<EngineSocket Default="e_us_scout_800_engine_2" Type="e_us_scout_old_harvester_scout_800, e_scout_light_experimental" />' in xml
    assert '<GearboxSocket Default="g_scout_800_default" Type="gearboxes_scouts_harvester_scout_800" />' in xml
    block = xml[xml.index("<Sounds\n"):xml.index("</Sounds>")]
    assert "tatra_805" not in block and 'MinDist="10.0"' in block
    assert '<EngineIdle_2d\tSound="trucks/harvester_scout_800/harvester_scout_800_idle_2d"\tIsSound2D="true" />' in block
    assert '<Reverse\tSound="" />' in block and block.count("Sound=") == 3
    assert not [ln for ln in xml.splitlines() if "Socket Default" in ln and "tatra_805" in ln]


def test_a_socket_without_types_is_refused():
    r = recipe.load(WANDERER)
    r.engine = {"default": "e_us_scout_800_engine_2", "types": []}
    try:
        truck_xml.fit(TEMPLATE, r)
    except ValueError as e:
        assert "EngineSocket" in str(e)
    else:
        raise AssertionError("an engine with no types was accepted")


def test_another_truck_gets_its_own_names_and_wheels():
    r = recipe.load(WANDERER)
    r.name, r.hub_f_x, r.track = "other", 1.5, 0.95
    xml = truck_xml.fit(TEMPLATE, r)
    assert "alpine_rescue" not in xml and "(1.5; 0.54; 0.95)" in xml


def test_addon_offsets_follow_the_body():
    r = recipe.load(WANDERER)
    assert gear.at_nose(r, (0.15, -0.25, 0.0)) == (0.15, -0.25, 0.0)
    r.nose_x, r.roof_y = 2.25, 2.45
    x, y, _ = gear.at_nose(r, (0.15, -0.25, 0.0))
    assert abs(x + 0.05) < 1e-9
    assert abs(gear.on_cab(r, (0.15, -0.04, 0.0))[1] + 0.24) < 1e-9


def test_a_recipes_own_axles_and_floor_place_the_running_gear():
    # 11-05: the Thunderbird set its own hubs and floor, but the frame, transfer case, shafts and
    # springs came from a bad arch measurement: the case landed behind the rear axle
    fixed = {"hub_f_x": 1.884, "hub_r_x": -1.462, "floor": 0.888}
    bad = {**MEASURED, "arches": [{"x": -1.47, "top": 0.526}, {"x": -2.44, "top": 0.487}]}
    d = derive.derive(bad, 0.534, 0.564, own_bumpers=True, fixed=fixed)
    assert -1.462 < d["shaft_ra"][0] < d["shaft_a"][0] < 1.884
    assert d["shaft_b"][0] == 1.884 - 0.325 and d["shaft_rb"][0] == -1.462 + 0.325
    assert abs(d["coilover"]["F"]["coil"][0] - 1.954) < 1e-6
    assert d["coil_z"][1] == 0.888 - 0.043


def test_running_gear_gate_catches_parts_off_their_axles():
    r = recipe.load(WANDERER)
    assert gates.running_gear(r) == []
    r.shaft_a = [-1.7, 0.66, 0.0]
    assert any("transfer case" in p for p in gates.running_gear(r))


def test_visual_damage_switch():
    r = recipe.load(ROOT / "recipes" / "thunderbird.json", measured=False)
    r.__dict__.update({k: getattr(recipe.load(WANDERER), k) for k in r.unmeasured})
    r.unmeasured = []
    r.finish()
    assert '<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tbird_57">' in truck_xml.fit(TEMPLATE, r)
    w = recipe.load(WANDERER)
    assert "AcceptVisualDamage" not in truck_xml.fit(TEMPLATE, w)


def test_mesh_material_gate_reads_the_geometry_not_the_header():
    head = b'<Material Name="tbird_57_body"/>'
    blob = len(head).to_bytes(4, "little") + head
    assert not gates.mesh_has_material(blob + b"mesh_roof_01\0\0\0", "tbird_57_body")
    assert gates.mesh_has_material(blob + b"mesh_roof_01\0tbird_57_body\0", "tbird_57_body")


def test_only_the_truck_mesh_header_says_truck():
    from truck_builder import textures
    r = recipe.load(WANDERER, measured=False)
    assert 'Type="Truck"' in textures.material_xml(r)
    assert 'Type="Truck"' not in textures.material_xml(r, addon=True)
