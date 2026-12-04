"""python -m pytest test_ds_nutz.py -- the parts of the D's Nutz tool that need no game install."""
import zipfile

import add_ds_nutz as t

TRUCK = """<_templates Include="trucks" />\r\n<Truck>\r\n\t<GameData Price="1">\r\n\t\t<AddonSockets>\r\n\t\t\t<Socket Names="honk" />\r\n\t\t</AddonSockets>\r\n\t</GameData>\r\n</Truck>\r\n"""
PAIR = """<TruckAddon>\n\t<GameData>\n\t\t<InstallSocket Type="DsNutsDon71" />\n\t</GameData>\n</TruckAddon>\n"""


def test_socket_name_carries_the_mod_id():
    assert t.socket("FJ_Bruiser", "3814860") == "DsNutsFJBruiserM3814860"
    assert t.socket("don_71", "123") != "DsNutsDon71"          # never the vanilla release's slot name


def test_add_then_remove_restores_the_class():
    x = t.add_socket(TRUCK, "DsNutsXM1", [-2.5, 0.42, 0], "BoneChassis_cdt")
    assert 'Socket Names="DsNutsXM1" Offset="(-2.5; 0.42; 0)" ParentFrame="BoneChassis_cdt"' in x
    assert x.index(t.MARK) < x.index("</GameData>")
    assert "\r\n" in x and "\n\t\t<AddonSockets>" not in x.replace("\r\n", "")
    assert t.remove_socket(x) == TRUCK


def test_pair_points_at_the_new_slot_only():
    out = t.pair_xml(PAIR, "DsNutsXM1")
    assert 'InstallSocket Type="DsNutsXM1"' in out and "DsNutsDon71" not in out


def test_rewrite_adds_replaces_and_drops(tmp_path):
    p = tmp_path / "a.pak"
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("keep.txt", b"keep")
        z.writestr("swap.txt", b"old")
        z.writestr("drop.txt", b"x")
    t.rewrite(p, {"swap.txt": b"new", "add.txt": b"add"}, {"drop.txt"})
    with zipfile.ZipFile(p) as z:
        assert sorted(z.namelist()) == ["add.txt", "keep.txt", "swap.txt"]
        assert z.read("keep.txt") == b"keep" and z.read("swap.txt") == b"new"


def test_number_format():
    assert t.f3([-2.0, 0.2240, 0]) == "(-2; 0.224; 0)"
