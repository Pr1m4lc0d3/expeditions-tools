"""Developer step: our own rims as one shareable mod -> out/rim_mod/ (pak + pc.pak), and rim_sets.json for the tool.

    python build_rim_mod.py

One wheel set per truck: the truck's stock set (its tires and rims unchanged, read from the game) plus our rims, built by
the Wheel Maker (I:/Expeditions/Custom Items/Wheel Library). Nothing of anyone else's is in it. Set and rim names must not
change once players have them: saves hold them. New rims go at the END of a list.
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = Path("I:/Expeditions/Custom Items/Wheel Library")
ORIG = Path("I:/Expeditions/Toolkit/RE/backups/wheellib_members")
import wheel_options as wo  # noqa: E402

ACT = ["wlib_gazsteel_act", "wlib_gazbead_act", "wlib_gazspoke_act"]


def fam(f):
    return [f"wlib_{d}_{f}" for d in ("beadlock", "slotmag", "wagon", "dwindow")]


def heavy(f):
    return [f"wlib_{d}_{f}" for d in ("gazsteel", "gazbead", "gazspoke")]


SETS = {   # set -> (stock set, trucks, recipes)
    "wlib_scout800": ("wheels_scout2", ["harvester_scout_800"],
                      ["cyber_beadlock_scout2", "wlib_beadlock_scout", "wlib_slotmag_scout", "wlib_wagon_scout", "wlib_dwindow_scout"]),
    "wlib_actaeon": ("wheels_medium_double_front", ["tuz_16_actaeon", "tuz_16_actaeon_PT", "tuz_16_actaeon_ultimate"], ACT),
    "wlib_c5": ("wheels_scout2", ["don_71", "don_71_ultimate", "afim_hornet", "siro_72", "cotco_canyon"], fam("c5")),
    "wlib_c5_khan317": ("wheels_khan_317_sentinel", ["khan_317_sentinel"], fam("c5")),   # same tires, its own stock set
    "wlib_l5": ("wheels_scout2", ["khan_lo4f"], fam("l5")),
    "wlib_l6": ("wheels_scout2", ["shiba_overlander"], fam("l6")),
    "wlib_dart": ("wheels_scout_shiba_dart_srv", ["shiba_dart_srv"], fam("dart")),
    "wlib_raptor": ("wheels_ford_f150_raptor", ["ford_f150_raptor"], fam("rap")),
    "wlib_y10": ("wheels_scout_yar_87", ["yar_87"], heavy("y10")),
    "wlib_y10_pug": ("wheels_scout_collie_PUG_293", ["collie_PUG_293"], heavy("y10")),   # same tires and rims as the Yar's
    "wlib_g6": ("wheels_scout_yar_87", ["tuz_302_capricon"], heavy("g6")),
    "wlib_m5": ("wheels_scout_yar_87", ["khan_39_marshall"], fam("m5")),
    "wlib_k6": ("wheels_tuz_93_kelpie", ["tuz_93_kelpie"], heavy("k6")),
    "wlib_traun": ("wheels_traun_br0d", ["traun_br0d"], fam("t5")),
    "wlib_f450": ("wheels_ford_f450_limited", ["ford_f450_limited"], ["wlib_handhole_f450", "wlib_wagon_f450"]),
}


def our_rims(recipes) -> list:
    out = []
    for n in recipes:
        d = json.loads((LIB / "recipes" / f"{n}.json").read_text(encoding="utf-8"))
        ui = "Cyber Beadlock" if n == "cyber_beadlock_scout2" else d["ui"]
        out += [(d["name"], k, f"{ui} - {v[0]}") for k, v in d["colours"].items()]
    return out


def main() -> int:
    out = HERE / "out" / "rim_mod"
    out.mkdir(parents=True, exist_ok=True)
    sets, _ = wo.read_game(wo.find_game() / "initial.pak")
    pak, pc = {}, {}
    for cls, (stock, trucks, recipes) in SETS.items():
        m, x = sets[stock]
        o = ORIG / m.replace("/", "__")
        x = o.read_bytes().decode("utf-8") if o.exists() else wo.clean(x)
        nl = "\r\n" if "\r\n" in x else "\n"
        lines = []
        for n, (name, colour, ui) in enumerate(our_rims(recipes), 1):
            k = f"prebuild/meshes/wheels_{name}_{colour}"
            pak[k] = (LIB / "built" / name / k).read_bytes()
            for t in {t.decode()[:-4].replace("/", "_") for t in re.findall(rb"[A-Za-z0-9_./-]+\.tga", pak[k])}:
                for f in (LIB / "built" / name / "prebuild/textures/pct").glob(f"{t}.pct*"):
                    pc["prebuild/textures/pct/" + f.name] = f.read_bytes()
                if f"prebuild/textures/pct/{t}.pct" not in pc:
                    raise SystemExit(f"{name}: no texture {t}")
            lines += [f'\t\t<TruckRim Mesh="wheels/{name}_{colour}" Name="lib_rim_{n}">', "\t\t\t<GameData>",
                      f'\t\t\t\t<UiDesc UiDesc="{ui}" UiName="{ui}" />', "\t\t\t</GameData>", "\t\t</TruckRim>"]
        j = x.rindex("</TruckRims>")
        j = x.rindex("\n", 0, j) + 1
        pak[f"classes/wheels/{cls}.xml"] = (x[:j] + nl.join(lines) + nl + x[j:]).encode("utf-8")
        print(f"{cls}: {len(lines) // 5} of our rims for {', '.join(trucks)}")
    for f, d in (("doc_wheels.pak", pak), ("pc.pak", pc)):
        with zipfile.ZipFile(out / f, "w", zipfile.ZIP_DEFLATED) as z:
            for n, b in sorted(d.items()):
                zi = zipfile.ZipInfo(n)
                zi.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(zi, b)
        with zipfile.ZipFile(out / f) as z:
            if z.testzip() or any(z.read(n) != b for n, b in d.items()):
                raise SystemExit(f"{f}: read-back failed")
        print(f"{f}: {len(d)} files, {(out / f).stat().st_size / 1e6:.1f} MB")
    (HERE / "rim_sets.json").write_text(json.dumps(
        {c: {"stock": s, "trucks": t, "rims": len(our_rims(r))} for c, (s, t, r) in SETS.items()}, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
