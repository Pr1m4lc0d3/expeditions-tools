"""The stock addons a truck offers: bumpers, racks, lights, cargo. Each points at or copies a stock part."""

from __future__ import annotations

import re

from . import paths

paths.setup()

BLACK = "g(52; 52; 54; 255)"
KEEP_COLOUR = re.compile(r"truck_res|ratchet|fastener|license|glass|_em$")


# Stock addon offsets are the Wanderer's, moved by how far this body differs: bumpers with the nose
# and the floor, racks with the roof and the body's middle, cab parts with the cab. Stock addon
# models can't be read for a preview, so check these in the garage on any new truck.
REF_NOSE, REF_FLOOR, REF_ROOF = 2.45, 1.018, 2.65


def shift(off, dx, dy):
    """off moved by dx, dy; the difference is worked out first, so none leaves off exact"""
    return (round(off[0] + dx, 4), round(off[1] + dy, 4), off[2])


def at_nose(r, off):
    return shift(off, r.nose_x - REF_NOSE, r.floor - REF_FLOOR)


def on_roof(r, off):
    return shift(off, (r.nose_x + r.tail_x) / 2, r.roof_y - REF_ROOF)


def on_cab(r, off):
    return shift(off, r.cab_dx, r.roof_y - REF_ROOF)


def camel(name: str) -> str:
    return "".join(w.capitalize() for w in name.split("_"))


def stock_bumpers(r) -> tuple[str, dict[str, bytes]]:
    """(the truck's AddonSockets block, {pak path: addon XML}) for this variant"""
    socks, files = [], {}
    for src, rows in r.stock_bumpers.items():
        for key, mesh, frame, body, mass, price, ui, off in rows:
            off = at_nose(r, off)
            sock = f"{camel(r.name)}FrontBumper{camel(key)}"
            socks.append(f'			<Socket Names="{sock}" Offset="({off[0]}; {off[1]}; {off[2]})" ParentFrame="ChassisBone_cdt" />')
            mf = f' ModelFrame="{body}"' if body else ""
            desc = ("The truck's own front bumper, fitted from the factory." if key == r.default_bumper else
                    f"The game's own {ui.split(' Bumper')[0]} bumper, fitted to this truck, with a mount for the front spare wheel.")
            files[f"classes/trucks/{r.name}_tuning/{r.name}_bumper_{key}.xml"] = f"""<TruckAddon>
	<PhysicsModel Mesh="{mesh}" MeshFrame="{frame}">
		<Body ImpactType="Truck" Mass="{mass}"{mf}>
			<Constraint Type="Rigid" />
		</Body>
	</PhysicsModel>
	<GameData
		CameraPreset="default"
		Category="fender_front"
		Price="{price}"
		UnlockByExploration="false"
		AddonUnlockByObjective="false"
		UnlockByRank="1"
	>
		<UiDesc UiDesc="{desc}" UiIcon30x30="" UiIcon40x40="" UiName="{ui}" />
		<InstallSocket Type="{sock}" />
	</GameData>
</TruckAddon>
""".encode("utf-8")
    block = (f'\t\t<AddonSockets DefaultAddon="{r.name}_bumper_{r.default_bumper}">\n'
             + "\n".join(socks) + "\n\t\t</AddonSockets>\n")
    # the spare wheel: its own socket at the same offset, needing our Reinforced bumper
    mesh, frame, body, needs = r.spare_wheel
    off = at_nose(r, next(row[7] for row in next(iter(r.stock_bumpers.values())) if row[0] == needs))
    sock = f"{camel(r.name)}FrontSpareWheel"
    block += (f"\t\t<AddonSockets>\n\t\t\t<Socket Names=\"{sock}\" Offset=\"({off[0]}; {off[1]}; {off[2]})\" "
              f"ParentFrame=\"ChassisBone_cdt\" />\n\t\t</AddonSockets>\n")
    files[f"classes/trucks/{r.name}_tuning/{r.name}_bumper_tuz_spare_wheel.xml"] = f"""<TruckAddon>
\t<WheelRepairsHide>
\t\t<Mesh Frame="{frame}" HideThreshold="0.0" />
\t</WheelRepairsHide>
\t<TruckData WheelRepairsCapacity="1" />
\t<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tuning/{mesh}" MeshFrame="{frame}">
\t\t<Body Collisions="None" Mass="50" ModelFrame="{body}">
\t\t\t<Constraint Type="Rigid" />
\t\t</Body>
\t</PhysicsModel>
\t<GameData
\t\tCameraPreset="default"
\t\tCategory="fender_front"
\t\tPrice="500"
\t\tUnlockByExploration="false"
\t\tUnlockByRank="1"
\t\tIsConsumable="true"
\t>
\t\t<UiDesc UiDesc="The Tuz 16's front spare wheel, on the Tuz 16 Reinforced Bumper." UiIcon30x30="" UiIcon40x40="" UiName="Tuz 16 Spare Wheel" />
\t\t<RequiredAddon Types="{r.name}_bumper_{needs}" />
\t\t<InstallSocket Type="{sock}" />
\t</GameData>
</TruckAddon>
""".encode("utf-8")
    return block, files


def removable_top(r) -> tuple[str, dict[str, bytes]]:
    """(the socket, {pak path: file}) for a top sold as an addon. No default, so the truck can run
    open: the Shiba Overlander's roof works the same way (shiba_overlander_roof.xml)."""
    sock = f"{camel(r.name)}Hardtop"
    block = (f'\t\t<AddonSockets>\n\t\t\t<Socket Names="{sock}" Offset="(0; 0; 0)" '
             f'ParentFrame="ChassisBone_cdt" />\n\t\t</AddonSockets>\n')
    addon = f"""<TruckAddon>
	<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tuning/{r.name}_roof" MeshFrame="roof_01">
		<Body Mass="40" ModelFrame="BoneRoof_cdt">
			<Constraint Type="Rigid" />
		</Body>
	</PhysicsModel>
	<GameData
		CameraPreset="roof"
		Category="top"
		IsCustomizable="true"
		Price="{r.top["price"]}"
		UnlockByExploration="false"
		UnlockByRank="1"
	>
		<UiDesc UiDesc="{r.top["desc"]}" UiIcon30x30="" UiIcon40x40="" UiName="{r.top["name"]}" />
		<InstallSocket Type="{sock}" />
	</GameData>
</TruckAddon>
"""
    return block, {f"classes/trucks/{r.name}_tuning/{r.name}_hardtop.xml": addon.encode("utf-8"),
                   f"prebuild/meshes/trucks_tuning_{r.name}_roof": r.top_mesh.read_bytes()}


def roof_rack(r) -> tuple[str, dict[str, bytes]]:
    """(the socket, {pak path: file}) for the truck's own roof rack (rack.py), sold as an addon in
    its own socket group, so it goes on with or without the top (the stock Shiba Overlander's
    roofrack works the same way: Category top, its own socket)."""
    K = r.rack
    sock = f"{camel(r.name)}Roofrack"
    needs = (f'\t\t<RequiredAddon Types="{r.name}_cage" />\n' if r.cage and r.cage.get("addon") else "")
    block = (f'\t\t<AddonSockets>\n\t\t\t<Socket Names="{sock}" Offset="(0; 0; 0)" '
             f'ParentFrame="ChassisBone_cdt" />\n\t\t</AddonSockets>\n')
    addon = f"""<TruckAddon>
	<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tuning/{r.name}_rack" MeshFrame="rack_01">
		<Body ImpactType="Truck" Mass="{K.get("mass", 30)}" ModelFrame="BoneRoofrack_cdt">
			<Constraint Type="Rigid" />
		</Body>
	</PhysicsModel>
	<GameData
		CameraPreset="roof"
		Category="top"
		IsCustomizable="false"
		Price="{K["price"]}"
		UnlockByExploration="false"
		UnlockByRank="1"
	>
		<UiDesc UiDesc="{K["desc"]}" UiIcon30x30="" UiIcon40x40="" UiName="{K["name"]}" />
{needs}		<InstallSocket Type="{sock}" />
	</GameData>
</TruckAddon>
"""
    return block, {f"classes/trucks/{r.name}_tuning/{r.name}_roofrack.xml": addon.encode("utf-8"),
                   f"prebuild/meshes/trucks_tuning_{r.name}_rack": r.rack_mesh.read_bytes()}


BUMPER_PIECES = ("fstock", "fbumper", "rstock", "rbumper")


def bumpers(r) -> tuple[str, dict[str, bytes]]:
    """(sockets, files) for the truck's own bumpers as addons (owner 11-13: the truck starts stock, the
    off-road parts are upgrades): a front and a rear socket, each with the model's chrome bumper as its
    default and the off-road bumper in its place. Laid out as the stock Yar 87's (front_bumper_default,
    rear_bumper_default). Recipe "bumper_addons": {"front": {"stock": {name, desc}, "offroad": {name,
    desc, price}}, "rear": {...}}"""
    B, block, files = r.bumper_addons, "", {}
    for end, (stock, offroad), cat, cam in (("front", ("fstock", "fbumper"), "fender_front", "default"),
                                             ("rear", ("rstock", "rbumper"), "rear", "Rear")):
        sock = f"{camel(r.name)}{end.capitalize()}Bumper"
        block += (f'\t\t<AddonSockets DefaultAddon="{r.name}_{stock}">\n\t\t\t<Socket Names="{sock}" '
                  f'Offset="(0; 0; 0)" ParentFrame="ChassisBone_cdt" />\n\t\t</AddonSockets>\n')
        for key, piece in (("stock", stock), ("offroad", offroad)):
            P = B[end][key]
            files[f"classes/trucks/{r.name}_tuning/{r.name}_{piece}.xml"] = f"""<TruckAddon>
	<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tuning/{r.name}_{piece}" MeshFrame="{piece}_01">
		<Body ImpactType="Truck" Mass="{P.get("mass", 40)}" ModelFrame="Bone{piece.capitalize()}_cdt">
			<Constraint Type="Rigid" />
		</Body>
	</PhysicsModel>
	<GameData
		CameraPreset="{cam}"
		Category="{cat}"
		IsCustomizable="true"
		Price="{P.get("price", 0)}"
		UnlockByExploration="false"
		UnlockByRank="1"
	>
		<UiDesc UiDesc="{P["desc"]}" UiIcon30x30="" UiIcon40x40="" UiName="{P["name"]}" />
		<InstallSocket Type="{sock}" />
	</GameData>
</TruckAddon>
""".encode("utf-8")
            files[f"prebuild/meshes/trucks_tuning_{r.name}_{piece}"] = r.piece_meshes[piece].read_bytes()
    return block, files


def rockers(r) -> tuple[str, dict[str, bytes]]:
    """(socket, files) for the rocker plates with their nerf bars as one addon (owner 11-13: the stock car
    has bare sills; the bars bolt to the plates, so they come as a set)"""
    K = r.rocker
    sock = f"{camel(r.name)}Rockers"
    block = (f'\t\t<AddonSockets>\n\t\t\t<Socket Names="{sock}" Offset="(0; 0; 0)" '
             f'ParentFrame="ChassisBone_cdt" />\n\t\t</AddonSockets>\n')
    addon = f"""<TruckAddon>
	<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tuning/{r.name}_rocker" MeshFrame="rocker_01">
		<Body ImpactType="Truck" Mass="{K.get("mass", 35)}" ModelFrame="BoneRocker_cdt">
			<Constraint Type="Rigid" />
		</Body>
	</PhysicsModel>
	<GameData
		CameraPreset="side_l"
		Category="miscellenious"
		IsCustomizable="false"
		Price="{K.get("price", 900)}"
		UnlockByExploration="false"
		UnlockByRank="1"
	>
		<UiDesc UiDesc="{K.get("desc", "Steel rocker plates under the doors with tube nerf bars bolted to them.")}" UiIcon30x30="" UiIcon40x40="" UiName="{K.get("name", "Rocker Plates and Nerf Bars")}" />
		<InstallSocket Type="{sock}" />
	</GameData>
</TruckAddon>
"""
    return block, {f"classes/trucks/{r.name}_tuning/{r.name}_rocker.xml": addon.encode("utf-8"),
                   f"prebuild/meshes/trucks_tuning_{r.name}_rocker": r.rocker_mesh.read_bytes()}


def roll_cage(r) -> tuple[str, dict[str, bytes]]:
    """(socket, files) for the roll cage as its own addon (owner 11-13: the truck starts without it,
    an upgrade to work for); the roof rack clamps to its rails, so the rack needs it"""
    K = r.cage
    sock = f"{camel(r.name)}RollCage"
    block = (f'\t\t<AddonSockets>\n\t\t\t<Socket Names="{sock}" Offset="(0; 0; 0)" '
             f'ParentFrame="ChassisBone_cdt" />\n\t\t</AddonSockets>\n')
    addon = f"""<TruckAddon>
	<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tuning/{r.name}_cage" MeshFrame="cage_01">
		<Body ImpactType="Truck" Mass="{K.get("mass", 45)}" ModelFrame="BoneCage_cdt">
			<Constraint Type="Rigid" />
		</Body>
	</PhysicsModel>
	<GameData
		CameraPreset="side_l"
		Category="miscellenious"
		IsCustomizable="false"
		Price="{K.get("price", 1500)}"
		UnlockByExploration="false"
		UnlockByRank="1"
	>
		<UiDesc UiDesc="{K.get("desc", "A tube roll cage over the cab. The roof rack clamps to its side rails.")}" UiIcon30x30="" UiIcon40x40="" UiName="{K.get("name", "Roll Cage")}" />
		<InstallSocket Type="{sock}" />
	</GameData>
</TruckAddon>
"""
    return block, {f"classes/trucks/{r.name}_tuning/{r.name}_cage.xml": addon.encode("utf-8"),
                   f"prebuild/meshes/trucks_tuning_{r.name}_cage": r.cage_mesh.read_bytes()}


def light_bar(r, L=None, pts=None, mesh=None, key="lightbar", needs="roofrack", frame="lightbar_01",
              bone="BoneLightbar_cdt") -> tuple[str, dict[str, bytes]]:
    """(socket, files) for the LED bar on the rack's front (rack.lightbar): its own mesh, a headlight
    beam and an LED flare at each cell, laid out as the stock tatra_805_spot_light_02 bar is. It
    needs the rack fitted first. The full rack's bar (fullrack.lightbar) goes in the same socket
    with its own mesh, class and rack"""
    L = L or r.rack["lightbar"]
    sock = f"{camel(r.name)}Lightbar"
    block = (f'\t\t<AddonSockets>\n\t\t\t<Socket Names="{sock}" Offset="(0; 0; 0)" '
             f'ParentFrame="ChassisBone_cdt" />\n\t\t</AddonSockets>\n')
    f3 = lambda v: f"{v:.3f}"
    pts = pts or r.lightbar_points                     # export space (x, left, up) -> engine (x, up, side)
    cx = sum(p[0] for p in pts) / len(pts); cz = sum(p[2] for p in pts) / len(pts)
    flares = "".join(f'\t\t\t<Flare _template="LED" Color="g(235; 230; 220) x 1.3" Size=".045" '
                     f'Pos="({f3(p[0])}; {f3(p[2])}; {f3(p[1])})" />\n' for p in pts)
    addon = f"""<_templates Include="trucks" />

<TruckAddon>
	<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tuning/{r.name}_{key}" MeshFrame="{frame}">
		<Body ImpactType="Truck" Mass="8" ModelFrame="{bone}">
			<Constraint Type="Rigid" />
		</Body>
	</PhysicsModel>
	<ModelAttachments _noinherit="True">
		<MainHeadLight>
			<Model _template="HeadLightRay" Org="({f3(cx)}; {f3(cz)}; 0)" ParentFrame="ChassisBone_cdt" />
{flares}			<Flare _template="BlueStreak" Color="g(220; 220; 255) x 0.3" Size=".7" Pos="({f3(cx)}; {f3(cz)}; 0)" />
		</MainHeadLight>
	</ModelAttachments>
	<MainHeadLight _template="Multiply2" />
	<GameData
		CameraPreset="roof"
		Category="top"
		IsCustomizable="false"
		Price="{L.get("price", 800)}"
		UnlockByExploration="false"
		UnlockByRank="1"
	>
		<UiDesc UiDesc="{L.get("desc", "")}" UiIcon30x30="" UiIcon40x40="" UiName="{L.get("name", "LED Light Bar")}" />
		<RequiredAddon Types="{r.name}_{needs}" />
		<InstallSocket Type="{sock}" />
	</GameData>
</TruckAddon>
"""
    return block, {f"classes/trucks/{r.name}_tuning/{r.name}_{key}.xml": addon.encode("utf-8"),
                   f"prebuild/meshes/trucks_tuning_{r.name}_{key}": (mesh or r.lightbar_mesh).read_bytes()}


def expedition_gear(r, xml: str) -> tuple[str, str, dict[str, bytes], list[str]]:
    """(truck XML with supply cameras, AddonSockets XML, {pak path: addon}, notes)"""
    import expedition_racks as er
    import expeditions_features as ef
    cls = f"classes/trucks/{r.name}.xml"
    members = {cls: xml.encode("utf-8")}
    socks, notes = er.fit(members, cls, None, (*r.gear_racks, *r.cab_racks),
                          {**{k: on_roof(r, v) for k, v in r.gear_racks.items()}, **{k: on_cab(r, v) for k, v in r.cab_racks.items()},
                           f"{r.gear_rack}.drone": on_roof(r, r.gear_offset)},
                          drones=(r.gear_rack,))
    # one box rack at a time: their own sockets go into one group (alternatives); the cab
    # rack keeps a group of its own
    rack_socks = []
    for key in r.gear_racks:
        t = members[f"classes/trucks/{r.name}_tuning/{r.name}_exp_{key}.xml"].decode("utf-8")
        rack_socks.append(re.search(r'<InstallSocket[^>]*Type="([^"]+)"', t).group(1))
    lines = []
    for n in rack_socks:
        m = re.search(rf'\t\t<AddonSockets>\n(\t\t\t<Socket Names="{n}"[^\n]*\n)\t\t</AddonSockets>\n', socks)
        if not m:
            raise SystemExit(f"rack socket {n} is not in a group of its own")
        lines.append(m.group(1)); socks = socks.replace(m.group(0), "")
    socks = "\t\t<AddonSockets>\n" + "".join(lines) + "\t\t</AddonSockets>\n" + socks
    # the stock rack waits on an objective; a renamed copy would never be unlocked by it.
    # And renamed _exp_ -> _gear_: pv.install runs expeditions_features, which deletes every
    # "_exp_" file as its own and regenerates only what it saved (it deleted all 28, 11-02)
    old, new = f"{r.name}_exp_".encode(), f"{r.name}_gear_".encode()
    files = {k.replace(f"{r.name}_exp_", f"{r.name}_gear_"):
             re.sub(rb'AddonUnlockByObjective="true"', b'AddonUnlockByObjective="false"', v).replace(old, new)
             for k, v in members.items() if k != cls}
    group = ""
    for stock, tag in r.cab_lights.items():
        text = er.game_classes()[f"classes/trucks/tatra_805_tuning/{stock}.xml"].decode("utf-8")
        sock = f"{camel(r.name)}{tag}"
        text = re.sub(r'(<InstallSocket[^>]*Type=")[^"]+"', rf'\g<1>{sock}"', text)
        files[f"classes/trucks/{r.name}_tuning/{r.name}_{tag.lower()}.xml"] = text.encode("utf-8")
        o = on_cab(r, r.cab_light_offset)
        group += f'\t\t\t<Socket Names="{sock}" Offset="({o[0]}; {o[1]}; {o[2]})" ParentFrame="ChassisBone_cdt" />\n'
    socks += f"\t\t<AddonSockets>\n{group}\t\t</AddonSockets>\n"
    m = on_roof(r, r.metal_detector)
    socks += (f'\t\t<AddonSockets>\n\t\t\t<Socket Names="ScoutMetalDetector" Offset="({m[0]}; {m[1]}; {m[2]})" '
              f'ParentFrame="ChassisBone_cdt" InCockpit="true" />\n\t\t</AddonSockets>\n')
    cargo, sock = f"{r.name}_cargo_interior", f"{camel(r.name)}CargoInterior"
    # DefaultAddon alone fits it only to a truck bought after it existed (owner 11-03: "the
    # rescue box cargo is unpurchaseable"); RequiredAddonIfNoConflicts fits it to every
    # truck, as the stock traun_br0d and khan_lo4f cargo sockets do
    socks += (f'\t\t<AddonSockets DefaultAddon="{cargo}" RequiredAddonIfNoConflicts="{cargo}">\n'
              f'\t\t\t<Socket Names="{sock}" '
              f'ParentFrame="ChassisBone_cdt" />\n\t\t</AddonSockets>\n')
    # no <Body>: the one stock addon on the invisible mesh (stuff_hood_honk_ahooga) declares
    # none, and a body with no ModelFrame left this unfittable (owner 11-03, twice)
    files[f"classes/trucks/{r.name}_tuning/{cargo}.xml"] = f"""<TruckAddon>
\t<PhysicsModel Mesh="{er.INVISIBLE_MESH}" />
\t<GameData
\t\tCameraPreset="default"
\t\tCategory="frame_addons"
\t\tIsCustomizable="false"
\t\tPrice="0"
\t\tUnlockByExploration="false"
\t\tUnlockByRank="1"
\t>
\t\t<UiDesc UiDesc="{r.cargo_desc}" UiIcon30x30="" UiIcon40x40="" UiName="{r.cargo_name}" />
\t\t<SideboardSlots Quantity="{r.sideboard_slots}" />
\t\t<InstallSocket Type="{sock}" />
\t</GameData>
</TruckAddon>
""".encode("utf-8")
    files.update(black_racks(r, files))
    xml, cams = ef.add_supply_cameras(xml)
    return xml, socks, files, notes + cams + [f"metal detector at {m}", f"{r.sideboard_slots} sideboard slots"]


def black_racks(r, files: dict[str, bytes]) -> dict[str, bytes]:
    """{pak path: mesh} for each r.black_racks copy; repoints its rack file at it"""
    import recolor_fob as rf
    out = {}
    for key, stock in r.black_racks.items():
        xml, geo = rf.read_mesh(f"trucks_tuning_{stock}")
        def paint(tag):
            t = tag.group(0)
            name = re.search(r'Name="([^"]+)"', t).group(1)
            if KEEP_COLOUR.search(name):
                return t
            t = re.sub(r'\s*DiffuseMultiplier="[^"]*"', "", t)
            return t.replace("<Material", f'<Material DiffuseMultiplier="{BLACK}"', 1)
        xml = re.sub(r"<Material\s[^>]*>", paint, xml)
        blob = rf.join_mesh(xml, geo)
        if rf.split_mesh(blob)[1] != geo:
            raise SystemExit(f"{stock}: geometry changed in the black copy")
        mine = f"{r.name}_{key}_rack_black"
        out[f"prebuild/meshes/trucks_tuning_{mine}"] = blob
        rack = f"classes/trucks/{r.name}_tuning/{r.name}_gear_{key}.xml"
        text = files[rack].decode("utf-8")
        new = text.replace(f'Mesh="trucks/tuning/{stock}"', f'Mesh="trucks/tuning/{mine}"')
        if new == text:
            raise SystemExit(f"{rack} does not use trucks/tuning/{stock}")
        files[rack] = new.encode("utf-8")
    return out


def carrier(r) -> tuple[str, dict[str, bytes]]:
    """(sockets, files) for the spare carrier (the body's own piece, export_cc0.py) and the spare
    wheel on it: a gear slot worth one wheel repair, laid out as the Jeep's rear bumper spare
    (build_cj7_rear_bumper.py gear_xml): consumable, needs the carrier, hidden once used."""
    C = r.carrier
    cs, ss = f"{camel(r.name)}Carrier", f"{camel(r.name)}SpareWheel"
    carrier_needs = (f'\t\t<RequiredAddon Types="{r.name}_rbumper" />\n' if r.bumper_addons else "")
    block = (f'\t\t<AddonSockets>\n\t\t\t<Socket Names="{cs}" Offset="(0; 0; 0)" ParentFrame="ChassisBone_cdt" />\n\t\t</AddonSockets>\n')
    files = {f"classes/trucks/{r.name}_tuning/{r.name}_carrier.xml": f"""<TruckAddon>
	<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tuning/{r.name}_carrier" MeshFrame="carrier_01">
		<Body ImpactType="Truck" Mass="25" ModelFrame="BoneCarrier_cdt">
			<Constraint Type="Rigid" />
		</Body>
	</PhysicsModel>
	<GameData
		CameraPreset="rear"
		Category="rear"
		IsCustomizable="true"
		Price="{C["price"]}"
		UnlockByExploration="false"
		UnlockByRank="1"
	>
		<UiDesc UiDesc="{C["desc"]}" UiIcon30x30="" UiIcon40x40="" UiName="{C["name"]}" />
{carrier_needs}		<InstallSocket Type="{cs}" />
	</GameData>
</TruckAddon>
""".encode("utf-8"),
             f"prebuild/meshes/trucks_tuning_{r.name}_carrier": r.carrier_mesh.read_bytes()}
    if C.get("spare"):
        S = C["spare"]
        block += (f'\t\t<AddonSockets>\n\t\t\t<Socket Names="{ss}" Offset="(0; 0; 0)" ParentFrame="ChassisBone_cdt" />\n\t\t</AddonSockets>\n')
        from . import spare
        # one spare per tyre size, all on the one slot; the player fits the one matching his tyres
        for R, t in spare.sizes(r):
            files[f"classes/trucks/{r.name}_tuning/{r.name}_spare_wheel{t}.xml"] = f"""<TruckAddon>
	<TruckData WheelRepairsCapacity="1" />
	<WheelRepairsHide>
		<Mesh Frame="spare_01" HideThreshold="0.0" />
	</WheelRepairsHide>
	<PhysicsModel AcceptVisualDamage="false" Mesh="trucks/tuning/{r.name}_spare{t}" MeshFrame="spare_01">
		<Body Collisions="None" Mass="15" ModelFrame="BoneSpare_cdt">
			<Constraint Type="Rigid" />
		</Body>
	</PhysicsModel>
	<GameData
		CameraPreset="supplies_rear"
		Category="rear"
		IsConsumable="true"
		IsCustomizable="false"
		Price="{S.get("price", 500)}"
		UnlockByExploration="false"
		UnlockByRank="1"
	>
		<UiDesc UiDesc="UI_TUNING_BUMPER_WHEEL_DESC" UiIcon30x30="" UiIcon40x40="" UiName="Spare Wheel ({spare.inches(R)} in)" />
		<RequiredAddon Types="{r.name}_carrier" />
		<InstallSocket Type="{ss}" />
	</GameData>
</TruckAddon>
""".encode("utf-8")
            files[f"prebuild/meshes/trucks_tuning_{r.name}_spare{t}"] = getattr(r, f"spare{t}_mesh").read_bytes()
    return block, files
