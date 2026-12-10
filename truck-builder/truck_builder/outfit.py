"""An expedition outfit on a truck's own cage or rack (owner 11-24, the Cybertruck: "slots for everything, including drones").

One mesh per supply at the origin; the truck's SOCKETS carry the positions (as the stock detector and drone carriers do), so thirty slots
cost three meshes. Recipe "outfit": {"layout": json {group: [[x, y, z], ...]} in body space (front -y, left +x, ground -0.018),
 "needs": {group: add-on types it requires}, "supplies": {group family: {kind: {"mesh": model_addons key, "capacity", "price", "mass"}}},
 "groups": {group: {"title", "family", "camera", "category"}}, "main": {"socket items": ...}}. The meshes are model_addons with "mesh_only".
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .model_addons import bone, camel, frame, mesh_name
from .rack_gear import CUSTOMIZABLE, KINDS, TAIL


def eng(p) -> str:
    return f"({-p[1]:.3f}; {p[2] + 0.018:.3f}; {p[0]:.3f})"


def sock(name: str, off: str) -> str:
    return f'\t\t\t<Socket Names="{name}" Offset="{off}" ParentFrame="ChassisBone_cdt" />\n'


def group(lines: str) -> str:
    return f"\t\t<AddonSockets>\n{lines}\t\t</AddonSockets>\n"


def game(cat, cam, price, name, desc, need, s, consumable=False, custom=False) -> str:
    return (f'\t<GameData\n\t\tCameraPreset="{cam}"\n\t\tCategory="{cat}"\n' + ('\t\tIsConsumable="true"\n' if consumable else "") +
            f'\t\tIsCustomizable="{"true" if custom else "false"}"\n\t\tPrice="{price}"\n\t\tUnlockByExploration="false"\n\t\tUnlockByRank="1"\n\t>\n'
            f'\t\t<UiDesc UiDesc="{desc}" UiIcon30x30="" UiIcon40x40="" UiName="{name}" />\n' +
            (f'\t\t<RequiredAddon Types="{need}" />\n' if need else "") + f'\t\t<InstallSocket Type="{s}" />\n\t</GameData>\n</TruckAddon>\n')


def body(r, key, mass, data="") -> str:
    return (f'<TruckAddon>\n{data}\t<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tuning/{mesh_name(r, key)}" MeshFrame="{frame(key)}">\n'
            f'\t\t<Body Collisions="None" ImpactType="Truck" Mass="{mass}" ModelFrame="{bone(key)}">\n\t\t\t<Constraint Type="Rigid" />\n\t\t</Body>\n\t</PhysicsModel>\n')


def addons(r) -> tuple[str, dict[str, bytes]]:
    O = r.outfit; L = json.loads(Path(O["layout"]).read_text()); c = camel(r.name)
    block, files = "", {}
    put = lambda n, x: files.__setitem__(f"classes/trucks/{r.name}_tuning/{r.name}_{n}.xml", x.encode("utf-8"))
    # ---- supply slots
    for g, G in O["groups"].items():
        for i, p in enumerate(L[g]):
            s = f"{c}{camel(g)}{i + 1}"; block += group(sock(s, eng(p)))
            need = G["needs"] if isinstance(G["needs"], str) else G["needs"][min(i // G["per"], len(G["needs"]) - 1)]
            for k, it in O["supplies"][G["family"]].items():
                # "fuel_as": "battery" (OREV 11-28): an electric truck must never carry or refill from fuel. The fuel slot
                # keeps its class NAME (fitted in saves: never remove a fitted class) but becomes its battery twin.
                src = O.get("fuel_as") if k == "fuel" and O.get("fuel_as") else k
                it = O["supplies"][G["family"]][src]
                attr, hide, ui = KINDS[src]; key = it["mesh"]
                data = f'\t<TruckData {attr}="{it["capacity"]}" />\n\t<{hide}>\n\t\t<Mesh Frame="{frame(key)}" HideThreshold="0.0" />\n\t</{hide}>\n'
                put(f"{g}_{i + 1}_{TAIL.get(k, k)}", body(r, key, it.get("mass", 15), data) +
                    game(G.get("category", "top"), G.get("camera", "supplies_roof"), it.get("price", 200), f"UI_TUNING_ROOFRACK_{ui}_NAME", f"UI_TUNING_ROOFRACK_{ui}_DESC",
                         need, s, True, src in CUSTOMIZABLE or bool(O.get("paintable"))))
            # "fuel_cargo" (OREV 11-29, owner "Yes"): a REAL fuel can as a third choice per slot, under a NEW class name
            # (<group>_<n>_fuelcan), so the electric truck can haul fuel to other trucks/bases. The old *_fuel classes stay
            # battery twins (fitted in saves). The truck itself has no FuelCapacity: fuel lives only in cans the player fits.
            if O.get("fuel_cargo"):
                it = O["supplies"][G["family"]]["fuel"]; attr, hide, ui = KINDS["fuel"]; key = it["mesh"]
                data = f'\t<TruckData {attr}="{it["capacity"]}" />\n\t<{hide}>\n\t\t<Mesh Frame="{frame(key)}" HideThreshold="0.0" />\n\t</{hide}>\n'
                put(f"{g}_{i + 1}_fuelcan", body(r, key, it.get("mass", 15), data) +
                    game(G.get("category", "top"), G.get("camera", "supplies_roof"), it.get("price", 200), f"UI_TUNING_ROOFRACK_{ui}_NAME", f"UI_TUNING_ROOFRACK_{ui}_DESC",
                         need, s, True, True))
    # ---- the main bay: one of drone carrier / detector / deck / tent
    # "deck" is optional (OREV 11-28: the Cargo Deck and its 15 extra slots dropped for fewer, larger supplies)
    M = O["main"]; D, T = M.get("deck"), M["tent"]
    lines = sock(f"{c}Detector", M["detector"]) + sock(f"{c}RoofDrone", M["drone"]) + (sock(f"{c}CargoDeck", "(0; 0; 0)") if D else "") + sock(f"{c}RoofTent", "(0; 0; 0)")
    block += group(lines)
    if D:
        put("deck", body(r, "og_deck", 12) + game("top", "roof", D["price"], D["name"], D["desc"], M["needs"], f"{c}CargoDeck"))
    cap = "".join(f' {a}="{v}"' for a, v in T["capacity"].items())
    put("tent", body(r, "og_tent", T["mass"], f"\t<TruckData{cap} />\n") + game("top", "roof", T["price"], T["name"], T["desc"], M["needs"], f"{c}RoofTent"))
    from .fullrack import TOOLS, _stock
    for key, (src, ui, _desc, kind) in TOOLS.items():
        n = key.replace("fullrack_", ""); s = f"{c}{'Detector' if kind == 'detector' else 'RoofDrone'}"; t = _stock(src)
        t, n1 = re.subn(r"<InstallSocket\b[^>]*/>", f'<InstallSocket Type="{s}" />', t)
        t = re.sub(r"[ \t]*<RequiredAddon\b[^>]*/>\r?\n", "", t)
        t, n2 = re.subn(r"([ \t]*)(<InstallSocket\b)", rf'\1<RequiredAddon Types="{M["needs"]}" />\n\1\2', t, count=1)
        t, n3 = re.subn(r'UiName="[^"]*"', f'UiName="{M["names"][n][0]}"', t); t, n4 = re.subn(r'UiDesc="[^"]*"', f'UiDesc="{M["names"][n][1]}"', t)
        if (n1, n2, n3, n4) != (1, 1, 1, 1):
            raise SystemExit(f"{key}: unexpected stock class shape {(n1, n2, n3, n4)}")
        t = t.replace('UnlockByExploration="true"', 'UnlockByExploration="false"')
        put(n, t)
    # ---- spare wheels, on their own mount
    S = O["spare"]; block += group(sock(f"{c}SpareWheel", "(0; 0; 0)"))
    for it in S["items"]:
        key = it["mesh"]
        data = f'\t<TruckData WheelRepairsCapacity="1" />\n\t<WheelRepairsHide>\n\t\t<Mesh Frame="{frame(key)}" HideThreshold="0.0" />\n\t</WheelRepairsHide>\n'
        put(key.replace("og_", ""), body(r, key, it.get("mass", 15), data) + game("rear", "supplies_default", it["price"], it["name"], "UI_TUNING_BUMPER_WHEEL_DESC", S["needs"], f"{c}SpareWheel", True, bool(O.get("paintable"))))
    # ---- the emergency reserve (OREV 11-29 owner "Yes, both"): every vanilla truck carries an invisible, always-fitted
    # estock add-on (Collie PUG 293: 50 repairs, 1 wheel repair, 5.0 battery; medium/large 75/100 for 5000/10000). Without
    # one the truck has 0 RepairsCapacity until a parts box is fitted, so it cannot pick up or carry spare parts.
    # Shape copied from [media]/classes/trucks/collie_PUG_293_tuning/collie_pug_293_estock_*.xml; fuel left out on an
    # electric truck. Recipe "reserve": [{"key", "price", "data": {attr: value}, "ui"}], the first is the socket default.
    R = O.get("reserve")
    if R:
        s = f"{c}Estock"
        block += f'\t\t<AddonSockets DefaultAddon="{r.name}_{R[0]["key"]}">\n{sock(s, "(0; 0; 0)")}\t\t</AddonSockets>\n'
        for lv in R:
            data = "".join(f'\n\t\t{a}="{v}"' for a, v in lv["data"].items())
            put(lv["key"], f'<_templates Include="trucks" />\n<TruckAddon>\n\t<TruckData{data}\n\t/>\n\t<PhysicsModel _template="Invisible" />\n'
                f'\t<GameData\n\t\tCameraPreset="default"\n\t\tCategory="miscellenious"\n\t\tIsEmergencyReserveAddon="true"\n\t\tPrice="{lv["price"]}"\n'
                f'\t\tUnlockByExploration="false"\n\t\tUnlockByRank="1"\n\t>\n'
                f'\t\t<UiDesc UiDesc="{lv["ui"]}_DESC" UiIcon30x30="" UiIcon40x40="" UiName="{lv["ui"]}_NAME" />\n'
                f'\t\t<InstallSocket Type="{s}" />\n\t</GameData>\n</TruckAddon>\n')
    return block, files
