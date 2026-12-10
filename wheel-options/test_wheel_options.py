import re
import shutil
import zipfile
import xml.dom.minidom as md

import pytest

import wheel_options as wo

PAKS = wo.find_game()


@pytest.fixture
def game(tmp_path, monkeypatch):
    shutil.copy2(PAKS / "initial.pak", tmp_path / "initial.pak")
    monkeypatch.setattr(wo, "running", lambda: [])
    monkeypatch.setattr(wo, "save_folders", lambda: [tmp_path / "saves"])
    (tmp_path / "saves").mkdir()
    (tmp_path / "mods/6600001").mkdir(parents=True)
    with zipfile.ZipFile(tmp_path / "mods/6600001/doc_wheels.pak", "w") as z:
        for c in wo.rim_sets():
            z.writestr(f"classes/wheels/{c}.xml", "x")
    real = wo.rim_mod
    monkeypatch.setattr(wo, "rim_mod", lambda: real([tmp_path / "mods"]))
    return tmp_path


def members(p):
    with zipfile.ZipFile(p / "initial.pak") as z:
        assert z.testzip() is None
        return {n: z.read(n) for n in z.namelist()}


def test_apply_then_remove_gives_back_every_byte(game):
    wo.remove(game)
    a = members(game)
    wo.apply(game)
    b = members(game)
    changed = [n for n in a if a[n] != b[n]]
    trucks = {t for s in wo.rim_sets().values() for t in s["trucks"]}
    assert changed and list(a) == list(b)
    assert all("/wheels/" in n or wo.stem(n) in trucks for n in changed)
    assert (game / "initial.pak").stat().st_size % 4096 == 0
    for n in (n for n in changed if "/wheels/" in n):
        x = b[n].decode("utf-8")
        part = x[x.index(wo.BEGIN):x.index(wo.END)]             # (some stock sets are not valid XML themselves)
        md.parseString("<r>" + part + "</r>")
        mine = [k for k in re.findall(r'<TruckRim\b[^>]*?Name="([^"]+)"', x) if k.startswith(wo.PREFIX)]
        assert mine and len(mine) == len(set(mine))
    assert "Nothing" in wo.apply(game)
    wo.remove(game)
    assert members(game) == a


def test_every_added_model_is_in_the_games_index():
    with zipfile.ZipFile(PAKS / "initial.pak") as z:
        idx = z.read(next(n for n in z.namelist() if n.endswith("load_list"))).lower()
    for rims in wo.catalog().values():
        for r in rims:
            assert b"wheels_" + r["mesh"].split("/")[1].lower().encode() in idx, r["mesh"]


def test_shared_set_takes_only_what_suits_every_truck():
    r = {"mesh": "wheels/r", "from": "s", "name": "R", "trucks": ["a"]}
    sets = {"s": ("m", '<TruckRim Mesh="wheels/r" Name="x">'), "c": ("m2", "")}
    assert wo.plan(sets, {"a": {"c"}}, {"c": [r]})
    assert not wo.plan(sets, {"a": {"c"}, "b": {"c"}}, {"c": [r]})


def test_a_fitted_rim_is_never_taken_out(game):
    wo.apply(game)
    b = members(game)
    sets, _ = wo.read_game(game / "initial.pak")
    name = sorted(set().union(*(wo.ours(x) for _, x in sets.values())))[0]
    (game / "saves" / "CompleteSave.dat").write_text(f'"rim":"{name}"')
    with pytest.raises(wo.Stop):
        wo.remove(game)
    assert members(game) == b


def test_game_open_stops(game, monkeypatch):
    monkeypatch.setattr(wo, "running", lambda: ["Expeditions.exe"])
    b = (game / "initial.pak").read_bytes()
    with pytest.raises(wo.Stop):
        wo.apply(game)
    assert (game / "initial.pak").read_bytes() == b


def test_our_set_replaces_the_stock_one_and_back(game):
    wo.remove(game)
    a = wo.truck_files(game / "initial.pak")
    wo.apply(game, {"harvester_scout_800"})
    b = wo.truck_files(game / "initial.pak")
    assert wo.sets_of(b["harvester_scout_800"][1]) == {"wlib_scout800_6600001"}
    assert b["tuz_16_actaeon"] == a["tuz_16_actaeon"]                       # not chosen
    (game / "saves" / "CompleteSave.dat").write_text('"wheelsType":"wlib_scout800_6600001"')
    with pytest.raises(wo.Stop):
        wo.remove(game)
    (game / "saves" / "CompleteSave.dat").unlink()
    wo.remove(game)
    assert wo.truck_files(game / "initial.pak") == a


def test_a_missing_rim_mod_is_reported_and_undone(game):
    wo.apply(game)
    shutil.rmtree(game / "mods")
    assert "isn't installed any more" in wo.notice(game)
    (game / "saves" / "CompleteSave.dat").write_text('"wheelsType":"wlib_scout800_6600001"')
    wo.remove(game)                                                          # the set is gone: it can't be kept
    assert not any(wo.swapped(x) for _, x in wo.truck_files(game / "initial.pak").values())
    assert wo.notice(game).startswith("Our own rims")
