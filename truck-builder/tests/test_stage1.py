import json
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import compare_pak  # noqa: E402
from truck_builder import fbx, gates, layout, recipe  # noqa: E402

WANDERER = ROOT / "recipes" / "wanderer.json"


def data():
    return json.loads(WANDERER.read_text(encoding="utf-8"))


def test_recipe_loads():
    r = recipe.load(WANDERER)
    assert r.name == "alpine_rescue" and r.truck_xml.is_file()


def test_missing_key_is_named():
    d = data()
    del d["hub_y"]
    with pytest.raises(recipe.RecipeError, match="hub_y"):
        recipe.Recipe(d, WANDERER.parent)


def test_unknown_key_is_named():
    with pytest.raises(recipe.RecipeError, match="wheelz"):
        recipe.Recipe({**data(), "wheelz": 1}, WANDERER.parent)


def test_missing_file_is_named():
    with pytest.raises(recipe.RecipeError, match="body_glb"):
        recipe.Recipe({**data(), "body_glb": "nowhere.glb"}, WANDERER.parent)


def test_chassis_is_the_only_root():
    nodes = layout.nodes(recipe.load(WANDERER))
    assert [n["name"] for n in nodes if n["parent"] is None] == ["ChassisBone_cdt"]


def test_every_strut_joins_frame_to_axle():
    for s in layout.struts(recipe.load(WANDERER)):
        assert s["axle"] in "FR" and s["top"] != s["bot"]


def link(child, parent):
    return b"S\x02\x00\x00\x00OOL" + struct.pack("<q", child) + b"L" + struct.pack("<q", parent)


def test_reroot_swaps_the_links(tmp_path, monkeypatch):
    monkeypatch.setattr(fbx.fbx_read if hasattr(fbx, "fbx_read") else __import__("saber.fbx_read", fromlist=["x"]), "records",
                        lambda p: ([("Model", [7, b"Armature\x00\x01Model", b"Null"]),
                                    ("Model", [9, b"ChassisBone_cdt\x00\x01Model", b"LimbNode"])], 7400))
    f = tmp_path / "t.fbx"
    f.write_bytes(link(7, 0) + link(9, 7))
    fbx.reroot_fbx(f)
    assert f.read_bytes() == link(9, 0) + link(7, 9)


def test_reroot_refuses_a_missing_link(tmp_path, monkeypatch):
    monkeypatch.setattr(__import__("saber.fbx_read", fromlist=["x"]), "records",
                        lambda p: ([("Model", [7, b"Armature\x00\x01Model", b"Null"]),
                                    ("Model", [9, b"ChassisBone_cdt\x00\x01Model", b"LimbNode"])], 7400))
    f = tmp_path / "t.fbx"
    f.write_bytes(link(7, 0))
    with pytest.raises(SystemExit):
        fbx.reroot_fbx(f)


def frame(parent, index, name):
    n = name.encode() + b"\x00"
    ident = struct.pack("<16f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
    return b"\x00" + struct.pack("<hHII", parent, index, 0, len(n)) + n + ident


def blob(*records):
    return struct.pack("<I", 0) + b"".join(records)


def test_root_frames_finds_a_second_root():
    assert gates.root_frames(blob(frame(-2, 0, "RootNode"), frame(0, 1, "ChassisBone_cdt"))) == ["RootNode"]


def test_root_frames_skips_mesh_records():
    assert gates.root_frames(blob(frame(-2, 0, "ChassisBone_cdt"), frame(-1, 1, "mesh_driveline"))) == ["ChassisBone_cdt"]


def test_compare_flags_a_changed_member():
    assert compare_pak.compare({"a": b"1"}, {"a": b"1"}) == []
    assert compare_pak.compare({"a": b"1"}, {"a": b"2"})
    assert compare_pak.compare({"a": b"1"}, {"b": b"1"})
