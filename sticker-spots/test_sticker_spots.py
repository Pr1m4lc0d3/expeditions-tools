"""sticker_spots: checks that need neither the game nor a truck mod.  python -m pytest test_sticker_spots.py"""
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

_here = Path(__file__).resolve().parent
for p in (_here, _here.parent, _here.parent.parent):            # repo folder, or the toolkit's tests/
    if (p / "sticker_spots.py").exists():
        sys.path.insert(0, str(p))
        break
import autofit  # noqa: E402
import spots_game as game  # noqa: E402
import sticker_spots as S  # noqa: E402

TRUCK = """<Truck>
\t<GameData>
\t\t<AddonSockets>
\t\t\t<Socket Names="Their_Own" />
\t\t</AddonSockets>
\t</GameData>
</Truck>
"""


def box_body(seam_x=None):
    """a 4 x 1.6 x 2 m box (x along, y up, z across) as triangles; seam_x cuts a 2 cm groove into both sides"""
    def quad(p0, p1, p2, p3):
        return [[p0, p1, p2], [p0, p2, p3]]
    x0, x1, y0, y1, z0, z1 = -2, 2, 0, 1.6, -1, 1
    T = []
    for z in (z0, z1):
        if seam_x is None:
            T += quad((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z))
        else:
            g = 0.02 if z > 0 else -0.02
            T += quad((x0, y0, z), (seam_x - .01, y0, z), (seam_x - .01, y1, z), (x0, y1, z))
            T += quad((seam_x + .01, y0, z), (x1, y0, z), (x1, y1, z), (seam_x + .01, y1, z))
            T += quad((seam_x - .01, y0, z - g), (seam_x + .01, y0, z - g), (seam_x + .01, y1, z - g),
                      (seam_x - .01, y1, z - g))
    T += quad((x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1))
    return np.array(T, float)


def spot(view, centre, w=0.6):
    right, down = S.AXES[view]
    return {"kind": "door_r" if view == "right" else "roof", "view": view, "centre": list(centre),
            "right": right, "down": down, "w": w, "h": w}


@pytest.fixture
def work(tmp_path, monkeypatch):
    base = tmp_path / "My Games" / "Expeditions" / "base"
    base.mkdir(parents=True)
    monkeypatch.setenv("STICKER_SPOTS_BASE", str(base))
    return base


def test_sockets_round_trip():
    x = S.with_sockets(TRUCK, ["StickerSpots_T_door_l", "StickerSpots_T_door_r"])
    assert x.count(S.MARK) == 1 and 'Names="StickerSpots_T_door_r"' in x and 'Names="Their_Own"' in x
    assert S.with_sockets(S.with_sockets(x, ["StickerSpots_T_hood"]), []) == TRUCK
    crlf = TRUCK.replace("\n", "\r\n")
    assert S.with_sockets(S.with_sockets(crlf, ["A"]), []) == crlf


def test_names_and_presets():
    n = S.names("Toyota_Tundra", "door_r")
    assert n["class"] == "stickerspots_toyota_tundra_door_r" and n["socket"] == "StickerSpots_Toyota_Tundra_door_r"
    p = S.presets([n["class"]])
    assert p.startswith('<_templates Include="trucks" />') and 'Name="stickerspots_toyota_tundra_door_r"' in p


def test_plan_checks(work):
    mod = Path("12345")
    S.write_plan(mod, "T", [spot("right", (0, 0.8)), spot("right", (1, 0.8))])
    with pytest.raises(SystemExit, match="share a name"):
        S.read_plan(mod, "T")
    S.write_plan(mod, "T", [dict(spot("right", (0, 0.8)), w=5)])
    with pytest.raises(SystemExit, match="size"):
        S.read_plan(mod, "T")
    S.write_plan(mod, "T", [dict(spot("right", (0, 0.8)), kind="Door R")])
    with pytest.raises(SystemExit, match="a-z"):
        S.read_plan(mod, "T")


def test_clear_spot_has_no_notes():
    m = autofit.Depth(box_body(), 0, 1, 2, -1)
    assert S.check(spot("right", (0.5, 0.8)), m, S.edges(m)) == []


def test_spot_over_a_seam_is_noted():
    m = autofit.Depth(box_body(seam_x=0.3), 0, 1, 2, -1)
    notes = S.check(spot("right", (0.4, 0.8)), m, S.edges(m))
    import re
    xs = [float(v) for n in notes if "top to bottom" in n for v in re.findall(r"-?\d+\.\d+", n)]
    assert xs and all(abs(x - 0.3) <= 0.02 for x in xs), notes
    assert S.check(spot("right", (-0.6, 0.8)), m, S.edges(m)) == []      # moved clear of it


def test_spot_off_the_body_is_noted():
    m = autofit.Depth(box_body(), 0, 1, 2, -1)
    assert S.check(spot("right", (1.9, 0.8)), m, S.edges(m)) == ["runs off the body"]


def test_picture_and_cached_views(work):
    T = box_body(seam_x=0.3)
    maps = S.maps_for(T)
    again = S.maps_for(T)                                    # read back from the saved views
    for v in S.VIEWS:
        assert np.array_equal(np.nan_to_num(maps[v].D), np.nan_to_num(again[v].D))
    spots = S.from_plan([spot("right", (0.4, 0.8)), spot("top", (0, 0), 1.0)], maps)
    png, problems = S.draw(spots, maps, "test", work / "t.png")
    assert png.exists() and problems["door_r"] and problems["roof"] == []


def test_patch_follows_the_surface():
    import patch_writer as pw
    tpl = (game.KIT / "meshes" / "sk_grid.mesh").read_bytes()
    m = autofit.Depth(box_body(), 0, 1, 2, -1)
    blob = pw.write(tpl, autofit.sampler(dict(spot("right", (0.5, 0.8)), map=m), 1.0))
    assert len(blob) == len(tpl)


def test_write_pak_round_trip(tmp_path):
    p = tmp_path / "a.pak"
    game.write_pak(p, {"classes/trucks/a.xml": b"<Truck/>", "x/y": b"\0" * 10})
    assert game.read_pak(p) == {"classes/trucks/a.xml": b"<Truck/>", "x/y": b"\0" * 10}
    with zipfile.ZipFile(p) as z:
        assert all(not i.extra for i in z.infolist())        # the engine skips members with extra fields
    assert not (tmp_path / "a.pak.writing").exists()


def test_join_split_mesh():
    b = game.join_mesh("<CombineXMesh/>", b"GEO")
    assert game.split_mesh(b) == ("<CombineXMesh/>", b"GEO")


def test_worn_reads_saves(work):
    st = work / "storage" / "abc"
    st.mkdir(parents=True)
    (st / "CompleteSave.dat").write_text(json.dumps({"addons": [{"name": "stickerspots_t_door_r_12345"}]})
                                         .replace(" ", ""))
    assert S.worn(["stickerspots_t_door_r", "stickerspots_t_hood"], "12345") == ["stickerspots_t_door_r"]
