"""Moves the positions in the truck XML template to fit this truck's body.

The template holds the Wanderer's numbers. Each rule moves one group of positions by how far this
truck differs from the Wanderer, so a recipe with the Wanderer's values leaves the text untouched.
"""

from __future__ import annotations

import re

from . import derive

TEMPLATE_NAME = "alpine_rescue"
REF_LAMP_FACE = -2.565
REF = {"nose": 2.45, "tail": -2.45, "hub_f": 1.35, "hub_r": -1.15, "track": 1.05, "hub_y": 0.54}
POS = re.compile(r'(?<![a-zA-Z])\(\s*(-?[\d.]+);\s*(-?[\d.]+);\s*(-?[\d.]+)\s*\)')


def fmt(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".") or "0"


def move(xml: str, pattern: str, fn) -> str:
    """Apply fn(x, y, z) -> (x, y, z) to the (x; y; z) in every line matching pattern. A position
    fn leaves alone keeps its exact text."""
    def line(m):
        text = m.group(0)
        def pos(p):
            old = tuple(float(g) for g in p.groups())
            new = fn(*old)
            return p.group(0) if new == old else f"({fmt(new[0])}; {fmt(new[1])}; {fmt(new[2])})"
        return POS.sub(pos, text)
    return re.sub(rf"^.*(?:{pattern}).*$", line, xml, flags=re.M)


def rename(text: str, r) -> str:
    """The template's class names to this truck's. Every class a truck ships carries its own name,
    so two trucks never share one."""
    return text.replace(TEMPLATE_NAME, r.name)


def socket(xml: str, tag: str, spec: dict) -> str:
    """The template's one <EngineSocket/> or <GearboxSocket/> replaced by the recipe's: the class
    fitted as standard and the classes the garage may swap in."""
    if not spec.get("default") or not spec.get("types"):
        raise ValueError(f"{tag}: the recipe needs a default and at least one type")
    new = f'<{tag} Default="{spec["default"]}" Type="{", ".join(spec["types"])}" />'
    xml, n = re.subn(rf"<{tag}\b[^>]*/>", lambda m: new, xml)
    if n != 1:
        raise ValueError(f"{tag}: the template holds {n} of them, not one")
    return xml


def sounds(xml: str, set_: dict) -> str:
    """Every line inside the template's <Sounds> block replaced by the recipe's, in its order.
    The block's own attributes (where the engine sits, how far it carries) stay the template's.
    An empty path switches that sound off; a name ending _2d is the cab's own copy."""
    def body(m):
        lines = [f'\t\t\t<{k}\tSound="{v}"' + ('\tIsSound2D="true"' if k.endswith("_2d") else "") + " />"
                 for k, v in set_.items()]
        return m.group(1) + "\n" + "\n".join(lines) + "\n\t\t" + m.group(2)
    xml, n = re.subn(r"(<Sounds\b[^>]*>)\s*\n.*?\n\s*(</Sounds>)", body, xml, flags=re.S)
    if n != 1:
        raise ValueError(f"Sounds: the template holds {n} blocks, not one")
    return xml


def drivetrain(xml: str, r) -> str:
    """Engine, gearbox and engine sound from the recipe; a recipe that names none keeps the template's."""
    if r.engine:
        xml = socket(xml, "EngineSocket", r.engine)
    if r.gearbox:
        xml = socket(xml, "GearboxSocket", r.gearbox)
    if r.sounds:
        xml = sounds(xml, r.sounds)
    return xml


def place_lamps(xml: str, L: dict) -> str:
    """Every light on its measured lens (recipe "lamps", export space [x, left, up] per lens, +side):
    head (HeadLight flares and beams, the front ignition flares), tail (stop, red running), reverse.
    A centre light (side 0) stays on the centre line. Flares go 1 cm proud of the lens; lights and
    beams on it (Espolon 11-12: every light sat inside the body, the template's places)."""
    def put(block, lens, proud):
        def one(m):
            a, b, c = (float(v) for v in m.group(2).split(";"))
            side = 0.0 if abs(c) < 0.05 else (lens[1] if c > 0 else -lens[1])
            x = lens[0] + (proud if m.group(1) == "Pos" else 0.0)
            return f'{m.group(1)}="({fmt(x)}; {fmt(lens[2])}; {fmt(side)})"'
        return re.sub(r'(Pos|Org)="\(([^)]*)\)"', one, block)
    head, tail, rev = L["head"], L["tail"], L.get("reverse", L["tail"])
    xml = re.sub(r"<HeadLight>.*?</HeadLight>", lambda m: put(m.group(0), head, 0.01), xml, flags=re.S)
    xml = re.sub(r"<StopSignals>.*?</StopSignals>", lambda m: put(m.group(0), tail, -0.01), xml, flags=re.S)
    xml = re.sub(r"<ReverseSignals>.*?</ReverseSignals>", lambda m: put(m.group(0), rev, -0.01), xml, flags=re.S)
    def ign(m):
        t = m.group(0)
        t = re.sub(r'<(Light|Flare) _template="IgnitionSignalRed"[^>]*>', lambda k: put(k.group(0), tail, -0.01), t)
        t = re.sub(r'<Flare _template="IgnitionSignalWhite"[^>]*>', lambda k: put(k.group(0), head, 0.01), t)
        return t
    return re.sub(r"<Ignition>.*?</Ignition>", ign, xml, flags=re.S)


def light_bars(xml: str, bars: dict) -> str:
    """A lamp that is a whole bar, not two points (owner 11-21, the Cybertruck's front and tail bars): a row of
    flares evenly across it. bars = {"head"|"stop"|"running": {"x", "up", "half", "n", "size"}}, engine space; the
    block's own beams and lights stay where place_lamps put them, the bar's two end flares are replaced.
      head    white flares in <HeadLight> and the white ignition glow
      stop    red flares in <StopSignals>
      running red flares in <Ignition> (the tail bar lit whenever the truck is running)"""
    def points(b):
        """a straight bar ({"x", "up", "half", "n"}), or one that follows the body ({"path": [[x, up, side], ...],
        "step"}: owner 11-21, the Cybertruck's front bar bends back at its corners). With "step" the flares sit that
        far apart along the path, close enough to overlap into one line rather than a row of dots."""
        if "path" not in b:
            n = b["n"]
            return [(b["x"], b["up"], -b["half"] + 2 * b["half"] * i / (n - 1)) for i in range(n)]
        P = [tuple(map(float, p)) for p in b["path"]]
        seg = [sum((q - p) ** 2 for p, q in zip(P[i], P[i + 1])) ** 0.5 for i in range(len(P) - 1)]
        total = sum(seg); n = max(2, round(total / b["step"]) + 1)
        out = []
        for k in range(n):
            s = total * k / (n - 1); i = 0
            while i < len(seg) - 1 and s > seg[i]:
                s -= seg[i]; i += 1
            t = s / seg[i] if seg[i] else 0
            out.append(tuple(P[i][j] + (P[i + 1][j] - P[i][j]) * t for j in range(3)))
        return out
    def row(b, tag, colour):
        return "".join(f'\n\t\t\t<Flare _template="{tag}" Color="{colour}" Size="{b["size"]}" '
                       f'Pos="({round(x, 3)}; {round(up, 3)}; {round(z, 3)})" />' for x, up, z in points(b))
    def swap(xml, block, tag, colour, b):
        def one(m):
            body = re.sub(rf'\s*<Flare _template="{tag}"[^>]*/>', "", m.group(0))
            return body.replace(f"</{block}>", row(b, tag, colour) + f"\n\t\t</{block}>")
        xml, n = re.subn(rf"<{block}>.*?</{block}>", one, xml, count=1, flags=re.S)
        if n != 1:
            raise SystemExit(f"light_bars: <{block}> not found once")
        return xml
    if bars.get("head"):
        xml = swap(xml, "HeadLight", "HeadLight", "g(245; 235; 220) x 1.1", bars["head"])
    if bars.get("stop"):
        xml = swap(xml, "StopSignals", "StopSignal", "g(255; 0; 0)x 1.5", bars["stop"])
    if bars.get("running"):
        xml = swap(xml, "Ignition", "IgnitionSignalRed", "g(255; 0; 0)x 0.5", bars["running"])
    if bars.get("running_front"):
        # the front bar as the running light (the real truck's bar is its DRL). Replaces the template's two big
        # white ignition glows, which floated 13 cm ahead of the Cybertruck's nose (owner 11-21 night shot); the
        # white ignition Light goes to the bar's middle point instead of the template's spot moved out with the nose.
        b = bars["running_front"]
        xml = swap(xml, "Ignition", "IgnitionSignalWhite", "g(255; 225; 180) x 0.4", b)
        mid = points(b)[len(points(b)) // 2]
        xml = re.sub(r'(<Light _template="IgnitionSignalWhite"[^>]*?Pos=")\([^)]*\)',
                     lambda m: f"{m.group(1)}({round(mid[0], 3)}; {round(mid[1], 3)}; {round(mid[2], 3)})", xml)
    return xml


def mirrors(xml: str, M: list, eye) -> str:
    """Live rear-view mirrors: one <Mirror> per glass inside <Cockpit> (the template has none; OREV 11-27 showed dark
    glass). The game's mirror camera looks from ViewPos off the plane whose normal is ReflectionDir (Saber's Mirror
    page), so that normal is the half-way vector between the reversed eye ray to the glass and where the driver should
    see: the eye ray then reflects onto "look". ClipDir is the glass's own normal. Engine space (x fwd, y up, z left)."""
    import numpy as np
    unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)
    f = lambda v: "(%s)" % "; ".join(f"{c:.3f}" for c in v)
    lines = []
    for m in M:
        d = unit(np.asarray(m["pos"], float) - np.asarray(eye, float))
        n = unit(unit(m["look"]) - d)
        lines.append(f'\t\t\t\t<Mirror MeshFrame="{m["frame"]}" Pos="{f(m["pos"])}" ClipDir="{f(unit(m["clip"]))}" '
                     f'ReflectionDir="{f(n)}" Size="{f(m["size"])}" FOVScale="{m.get("fov", 1.5)}" '
                     f'CurveAngle="{m.get("curve", 10)}" ClipOffset="{m.get("clip_offset", 0.025)}" />')
    block = "\n".join(lines)
    if re.search(r"<Mirror\b", xml):
        raise ValueError("mirrors: the template already has <Mirror> lines")
    xml, n = re.subn(r"(<Cockpit\b[^>]*?)\s*/>", lambda k: k.group(1) + ">\n" + block + "\n\t\t\t</Cockpit>", xml)
    if n == 0:
        xml, n = re.subn(r"(<Cockpit\b[^>]*>)", lambda k: k.group(1) + "\n" + block, xml)
    if n != 1:
        raise ValueError(f"mirrors: expected one <Cockpit>, found {n}")
    return xml


def electric(xml: str, E: dict) -> str:
    """A truck that runs on its battery, not fuel (owner 11-21, the Cybertruck). As the DLC cargo drone (EXP_DLC_06
    drone_cargo.xml, the one stock vehicle that does): <TruckData EnergySourceType="Electricity"> with its charge
    (ElectricChargeCapacity) drained by the engine's FuelConsumption x ElectricityWasteModifier, no FuelCapacity, and
    a <Battery> damage block next to the <FuelTank> (which must stay, see below). E = {"capacity", "waste"}; capacity / waste = the range a fuel
    tank of that many litres gives. The same charge powers the detector and drones."""
    m = re.search(r"<TruckData\s[^>]*>", xml)
    if not m:
        raise SystemExit("electric: no <TruckData>")
    # MEASURED 11-21 (IDA, sub_140E11820; RE/PATCH_LOG.md): the game reads <Battery> and ElectricityWasteModifier ONLY
    # when IsWheelDrone="true", and without them the truck drains fuel (owner saw it). E["wheel_drone"] sets that flag:
    # an experiment, built only into a separate test truck until the owner has seen what else the flag changes.
    td = re.sub(r'\s(?:FuelCapacity|ElectricChargeCapacity|EnergySourceType|ElectricityWasteModifier|IsWheelDrone)="[^"]*"', "", m.group(0))
    td = td[:-1].rstrip() + (f' ElectricChargeCapacity="{E["capacity"]}" ElectricityWasteModifier="{E.get("waste", 1.0)}"'
                             f' EnergySourceType="Electricity"' + (' IsWheelDrone="true"' if E.get("wheel_drone") else "") + ">")
    xml = xml[:m.start()] + td + xml[m.end():]
    battery = ('<Battery DamageCapacity="100" CriticalDamageThreshold="0.20" DamagedMinBatteryCapacityMultiplier="0.9" '
               'DamagedMaxBatteryCapacityMultiplier="0.5" />')
    # the <FuelTank> stays: 11-21 18:15 with it removed the world froze on load. SSL dump: the HUD's
    # HudLeftRepairRefuelPanelView.UpdateFuelTankStatus got damageCapacity 0 for the current truck and failed, and the
    # truck effects then failed every frame. The drone has no tank, but the drone never takes that HUD panel.
    xml, n = re.subn(r"(<FuelTank\s[^>]*/>)", lambda m: m.group(1) + "\n\t\t" + battery, xml, count=1)
    if n != 1:
        raise SystemExit("electric: <FuelTank .../> not found once")
    # no tailpipe smoke (owner 11-27, OREV puffed exhaust): stock Step 310E and Tuz 108 Warthog ship with no <Exhaust>
    xml = re.sub(r"[ \t]*<Exhaust\s[^>]*/>[ \t]*\r?\n?", "", xml)
    return xml


def fit(xml: str, r) -> str:
    xml = rename(xml, r)
    xml = drivetrain(xml, r)
    if not r.visual_damage:                           # collision dents; 47 stock trucks switch them off the same way
        xml = xml.replace("<PhysicsModel Mesh=", '<PhysicsModel AcceptVisualDamage="false" Mesh=', 1)
    if r.inventory is not None:                       # field-loot slots in the truck itself
        xml = re.sub(r'<Inventory MaxLimit="\d+"', f'<Inventory MaxLimit="{r.inventory}"', xml, count=1)
    if r.store:                                       # OREV 11-28: price/recovery measured against vanilla scouts, body mass
        S = r.store
        for key, pat in (("price", r'(<GameData\b[^>]*?\bPrice=")\d+"'), ("recovery", r'(<GameData\b[^>]*?\bRecoveryPrice=")\d+"')):
            if key in S:
                xml, n = re.subn(pat, lambda m: f'{m.group(1)}{S[key]}"', xml, count=1, flags=re.S)
                if n != 1:
                    raise SystemExit(f"store.{key}: GameData attribute not found")
        if "mass" in S:
            xml, n = re.subn(r'(<PhysicsModel\b[^>]*>\s*(?:<NetSync[^>]*/>\s*)?<Body\b[^>]*?\bMass=")[\d.]+"',
                             lambda m: f'{m.group(1)}{S["mass"]}"', xml, count=1, flags=re.S)
            if n != 1:
                raise SystemExit("store.mass: the truck body's Mass not found")
        W = S.get("wheel_defaults") or {}
        for key, attr in (("rim", "DefaultRim"), ("tire", "DefaultTire")):
            if key in W:
                xml, n = re.subn(rf'{attr}="[^"]*"', f'{attr}="{W[key]}"', xml, count=1)
                if n != 1:
                    raise SystemExit(f"store.wheel_defaults.{key}: {attr} not found")
    if not r.detector:                                # keeps the installer from adding a ScoutMetalDetector socket
        xml = xml.replace("<Truck>", "<Truck>\n\t<!-- no_metal_detector -->", 1)
    if r.category:                                    # the garage's class: SCOUT, OFFROAD, ... (stock harvester_scout_800: SCOUT)
        xml = re.sub(r'TruckType="[^"]*"', f'TruckType="{r.category.upper()}"', xml, count=1)
    xml = re.sub(r'UiName="[^"]*"', lambda m: f'UiName="{r.ui_name}"', xml, count=1)
    xml = re.sub(r'(<UiDesc\s+UiDesc=")[^"]*"', lambda m: f'{m.group(1)}{r.ui_desc}"', xml, count=1)
    if r.hub_y != REF["hub_y"]:                       # the offered sizes keep their steps round the default
        xml = re.sub(r'(<CompatibleWheels Scale=")([\d.]+)"',
                     lambda m: f'{m.group(1)}{round(float(m.group(2)) + r.hub_y - REF["hub_y"], 3)}"', xml)
    if r.wheel_types:                                 # only these classes: one line each, the template's list dropped
        lines = [ln for ln in xml.split("\n") if "<CompatibleWheels " in ln]
        if not lines:
            raise SystemExit("wheel_types: no CompatibleWheels in the template")
        ind = re.match(r"[ \t]*", lines[0]).group(0)
        scale = re.search(r'Scale="([\d.]+)"', lines[0]).group(1)
        new = "\n".join(f'{ind}<CompatibleWheels Scale="{scale}" Type="{t}" />' for t in r.wheel_types["types"])
        out, put = [], False
        for ln in xml.split("\n"):
            if "<CompatibleWheels " in ln:
                if not put:
                    out.append(new); put = True
                continue
            out.append(ln)
        xml = "\n".join(out)
        xml = re.sub(r'DefaultWheelType="[^"]*"', f'DefaultWheelType="{r.wheel_types["default"]}"', xml)
    if r.tyres:                                       # {"sizes": [radius m, default first], "no_lift_max": radius}
        def sizes(m):
            kind = m.group(2)
            return "\n".join(f'{m.group(1)}<CompatibleWheels Scale="{s}" Type="{kind}" />' for s in r.tyres["sizes"])
        xml = re.sub(r'([ \t]*)<CompatibleWheels Scale="[\d.]+" Type="([^"]+)" />', sizes, xml)
        # one line per size per type: the template listed each type several times
        seen, out = set(), []
        for line in xml.split("\n"):
            m = re.search(r'<CompatibleWheels Scale="([\d.]+)" Type="([^"]+)"', line)
            if m and m.groups() in seen:
                continue
            if m:
                seen.add(m.groups())
            out.append(line)
        xml = "\n".join(out)
        # bigger tyres than this need a suspension upgrade, the lift kit
        xml = re.sub(r'MaxWheelRadiusWithoutSuspension="[^"]*"', f'MaxWheelRadiusWithoutSuspension="{r.tyres["no_lift_max"]}"', xml)
    dn, dt = r.nose_x - REF["nose"], r.tail_x - REF["tail"]
    dy = r.hub_y - REF["hub_y"]
    if r.hub_f_x != REF["hub_f"] or r.hub_r_x != REF["hub_r"] or r.track != REF["track"] or dy:
        def wheel(x, y, z):
            return ((r.hub_f_x if x > 0 else r.hub_r_x), r.hub_y, r.track)
        xml = move(xml, r"<Wheel Location", wheel)
    if r.cab_dx or r.cab_dz or r.cab_ys != 1.0:
        cab = lambda x, y, z: (x + r.cab_dx, y + r.cab_dz, z * r.cab_ys)
        xml = move(xml, r"\bPos=\"\(1\.30; 1\.57|SteeringWheelPos=|ViewPos=\"\(1\.32", cab)
    if r.driver:                                      # a seat unlike the Wanderer cab's: each point set on its own
        fmt = lambda v: "(%s)" % "; ".join(str(round(c, 3)) for c in v)
        xml = re.sub(r'(<Driver\b[^>]*?\s)Pos="[^"]*"', lambda m: f'{m.group(1)}Pos="{fmt(r.driver["pos"])}"', xml)
        xml = re.sub(r'SteeringWheelPos="[^"]*"', lambda m: f'SteeringWheelPos="{fmt(r.driver["wheel"])}"', xml)
        xml = re.sub(r'(<Cockpit\b[^>]*?\s)ViewPos="[^"]*"', lambda m: f'{m.group(1)}ViewPos="{fmt(r.driver["view"])}"', xml)
        if r.driver.get("view_dir"):                  # where the cockpit camera looks (OREV 11-27: down onto the road)
            xml = re.sub(r'(<Cockpit\b[^>]*?\s)ViewDir="[^"]*"', lambda m: f'{m.group(1)}ViewDir="{fmt(r.driver["view_dir"])}"', xml)
        if r.driver.get("anim"):                      # Scout / Truck / HeavyTruck: how the driver sits
            xml = re.sub(r'(<Driver\b[^>]*?\s)AnimationSet="[^"]*"', lambda m: f'{m.group(1)}AnimationSet="{r.driver["anim"]}"', xml)
        if r.driver.get("legs"):                      # LegsOffset (OREV 11-29: the template's (0; .15; .05) raised the knees;
            xml = re.sub(r'(<Driver\b[^>]*?\s)LegsOffset="[^"]*"',   # vanilla Scout trucks use (0; 0; -0.1))
                         lambda m: f'{m.group(1)}LegsOffset="{fmt(r.driver["legs"])}"', xml)
    dz = r.tail[1] - 0.88
    if dt or dz or r.tail[0] != 1.05:
        # lamps follow their lenses, which can sit well ahead of a body's rear bumper
        dl = dt if r.tail_lamp_x is None else r.tail_lamp_x - REF_LAMP_FACE
        lamp = lambda x, y, z: (x + dl, y + dz, z * r.tail[0] / 1.05)
        xml = move(xml, r"Signal.*Pos=\"\(-2\.|BlueStreak.*Pos=\"\(-2\.", lamp)
        back = lambda x, y, z: (x + dt, y, z)
        xml = move(xml, r"Exhaust|WinchSocket Pos=\"\(-", back)
    if dn:
        front = lambda x, y, z: (x + dn, y, z)
        xml = move(xml, r"WinchSocket Pos=\"\(2|<HeadLight _template|<Steam|<Snorkel|IgnitionSignalWhite\" Size", front)
    if r.headlamps[0] != [2.47, 0.89, 1.17]:
        x, z, y = r.headlamps[0]                                      # recipe: export space (x, left, up)
        lamp = lambda a, b, c: (x, y, z if c > 0 else -z)
        xml = move(xml, r"(?:HeadLight|BlueStreak|IgnitionSignalWhite).*Pos=\"\(2\.47", lamp)
    if r.lamps:
        xml = place_lamps(xml, r.lamps)
    if getattr(r, "light_bars", None):
        xml = light_bars(xml, r.light_bars)
    if getattr(r, "electric", None):
        xml = electric(xml, r.electric)
    if getattr(r, "snorkel", None):                   # intake height: no engine water damage below it (owner 11-27)
        v = "(%s)" % "; ".join(str(round(c, 3)) for c in r.snorkel)
        xml, n = re.subn(r"<Snorkel\b[^>]*/>", f'<Snorkel Origin="{v}" Pos="{v}" />', xml)
        if n != 1:
            raise ValueError(f"snorkel: expected one <Snorkel> in the truck xml, found {n}")
    if getattr(r, "mirrors", None):
        xml = mirrors(xml, r.mirrors, r.driver["view"])
    if getattr(r, "independent", False):
        xml = independent_axles(xml)
    if r.engine_bay:                                  # {"steam": [x, up, side], "damage": [min, max]}, engine space
        # steam sits at <Steam Origin>. The semitransparent engine shown at start-up and on damage is drawn at
        # the ENGINE SOUND emitter, <Sounds Origin> (+ParentFrame): read in the exe 11-17 -- sub_140AF1C20 takes
        # the world transform of truck data +2136, which the parser fills from <Sounds Origin>. Neither Steam
        # nor the engine DamageArea moves it (both tried in game 11-16/17).
        fmt = lambda v: "(%s)" % "; ".join(str(c) for c in v)
        xml = re.sub(r'<Steam Origin="[^"]*"', f'<Steam Origin="{fmt(r.engine_bay["steam"])}"', xml, count=1)
        if r.engine_bay.get("sound"):
            xml, n = re.subn(r'(<Sounds\s[^>]*?\sOrigin=")[^"]*(")', lambda m: m.group(1) + fmt(r.engine_bay["sound"])[1:-1].join("()") + m.group(2), xml, count=1)
            if n != 1:
                raise SystemExit("engine_bay.sound: the truck's <Sounds Origin> was not found once")
        if r.engine_bay.get("damage"):
            lo, hi = r.engine_bay["damage"]
            xml = re.sub(r'(<DamageArea Type="Engine") Min="[^"]*" Max="[^"]*"',
                         lambda m: f'{m.group(1)} Min="{fmt(lo)}" Max="{fmt(hi)}"', xml, count=1)
    return xml


def independent_axles(xml: str) -> str:
    """the template's <Axles> block as one independent axle per wheel (layout.CORNER_BONES), as the Tatra 805's"""
    from .layout import CORNER_BONES
    axles = "".join(f'\n\t\t\t<Axle Frame="{CORNER_BONES[c]}" IsIndependent="true" />' for c in ("FL", "FR", "RL", "RR"))
    xml, n = re.subn(r"<Axles>.*?</Axles>", lambda m: "<Axles>" + axles + "\n\t\t</Axles>", xml, count=1, flags=re.S)
    if n != 1:
        raise SystemExit("independent: the template's <Axles> block was not found once")
    return xml


def springs(susp: str, k: dict | None) -> str:
    """scale spring Strength per axle in every suspension set: {"rear": 1.25} (owner 11-17: the Espolon's
    rear carries the full rack, tent, boards, spare and carrier, and sagged). Height and damping untouched."""
    if not k:
        return susp
    def one(m):
        el = m.group(0)
        w = re.search(r'WheelType="([^"]*)"', el)
        f = k.get(w.group(1)) if w else None
        if not f:
            return el
        return re.sub(r'(Strength=")([0-9.]+)(")', lambda s: f"{s.group(1)}{round(float(s.group(2)) * f, 5)}{s.group(3)}", el)
    out, n = re.subn(r"<Suspension\s[^>]*>", one, susp)
    return out
