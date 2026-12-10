"""The truck's own engines, gearboxes and locking diff (owner 11-14, the Espolon's 351 Windsor).

Each engine and gearbox is a class file in the truck's own mod (a mod class is filed under its mod,
so another mod's never resolves); the truck's EngineSocket / GearboxSocket list ours first, then
the types the recipe already names (kept so a save with those parts fitted stays valid). The
locking diff is laid out as the stock trucks' (cotco_canyon: DiffLockType="Uninstalled", an
AddonSockets block with one socket, and an invisible TruckAddon with DiffLockInstalled).

Every part can be locked behind an objective ("lock": true). Off until the missions exist: a
locked part with no map to unlock it stays locked forever. Reward ids: engines and gearboxes by
their Name, the lockers as <truck>_lockers_<mod id>.

Recipe "powertrain": {"lock": false, "only_own": false,
  "engines": [{"name", "ui_name", "ui_desc", "torque", "fuel", "damage", "responsiveness", "price"}],
  "gearboxes": [{"name", "ui_name", "ui_desc", "gears": [angvel...], "high": angvel|null,
                 "reverse", "lower_plus": bool, "manual": bool, "fuel", "awd", "damage", "price"}],
  "lockers": {"ui_name", "ui_desc", "price"}}
"""
from __future__ import annotations

import re
from xml.sax.saxutils import quoteattr


def _lock(P) -> str:
    return "true" if P.get("lock") else "false"


def engine_file(r, e: dict, lock: str) -> tuple[str, str]:
    stem = f"e_{r.name}_{e['name']}"
    xml = f"""<_templates Include="trucks"/>
<EngineVariants>
	<Engine
		CriticalDamageThreshold="0.6"
		DamageCapacity="{e.get('damage', 120)}"
		DamagedConsumptionModifier="{e.get('damaged_consumption', 1.3)}"
		EngineResponsiveness="{e.get('responsiveness', 0.06)}"
		FuelConsumption="{e['fuel']}"
		Name="{r.name}_{e['name']}"
		Torque="{e['torque']}"
		DamagedMinTorqueMultiplier="1.0"
		DamagedMaxTorqueMultiplier="{e.get('damaged_max_torque', 0.65)}"
		MaxDeltaAngVel="0.03"
		BrakesDelay="0.35"
		EngineTowingTorqueModifier="1.0"
	>
		<GameData
			Price="{e.get('price', 1000)}"
			UnlockByExploration="false"
			AddonUnlockByObjective="{lock}"
			UnlockByRank="1"
		>
			<UiDesc
				UiDesc={quoteattr(e['ui_desc'])}
				UiIcon30x30=""
				UiIcon40x40=""
				UiName={quoteattr(e['ui_name'])}
			/>
		</GameData>
	</Engine>
</EngineVariants>
"""
    return stem, xml


MANUAL = ('IsManualReverseGear="true" IsManualHighGear="true" EngineStallAccelLimit="0.75" '
          'ManualHigh1AccelLimit="0.5" FuelModifierManualHigh1="1.7" ManualHigh2AccelLimit="0.74" '
          'FuelModifierManualHigh2="1.5" ManualHigh3AccelLimit="0.75" FuelModifierManualHigh3="1.35" '
          'ManualHigh4AccelLimit="0.85" FuelModifierManualHigh4="1.2" ManualHighAccelLimit="1.0" '
          'FuelModifierManualHigh="1.05" ManualReverse1AccelLimit="0.33" FuelModifierManualReverse1="1.1" '
          'ManualReverse2AccelLimit="0.66" FuelModifierManualReverse2="1.0" ManualReverseAccelLimit="1.0" '
          'FuelModifierManualReverse="0.9"')     # vanilla g_scout_800_finetune's


def gearbox_file(r, g: dict, lock: str) -> tuple[str, str]:
    stem = f"g_{r.name}_{g['name']}"
    n = len(g["gears"])
    # fuel modifiers fall from 1.65 in first to 0.95 in top, as the stock boxes'
    fm = [round(1.65 - 0.7 * i / max(n - 1, 1), 2) for i in range(n)]
    gears = "\n".join(f'\t\t<Gear AngVel="{a}" FuelModifier="{f}" />' for a, f in zip(g["gears"], fm))
    high = g.get("high")
    hi_line = f'\t\t<HighGear AngVel="{high}" FuelModifier="1.15" />\n' if high else ""
    off = g.get("lower_plus") or g.get("manual")
    params = (f'IsHighGearExists="{"true" if high else "false"}" IsLowerGearExists="true" '
              f'IsLowerPlusGearExists="{"true" if g.get("lower_plus") else "false"}" '
              f'IsLowerMinusGearExists="{"true" if g.get("lower_plus") else "false"}"'
              + (' IsManualLowGear="true"' if g.get("lower_plus") else "")
              + (" " + MANUAL if g.get("manual") else ""))
    xml = f"""<_templates Include="trucks"/>
<GearboxVariants>
	<Gearbox
		AWDConsumptionModifier="{g.get('awd', 1.5)}"
		CriticalDamageThreshold="0.55"
		DamageCapacity="{g.get('damage', 120)}"
		DamagedConsumptionModifier="1.4"
		FuelConsumption="{g.get('fuel', 2.2)}"
		IdleFuelModifier="0.15"
		Name="{r.name}_{g['name']}"
		MinBreakFreq="0.0"
		MaxBreakFreq="{25.0 if off else 15.0}"
	>
		<ReverseGear AngVel="{g.get('reverse', 2.0)}" FuelModifier="0.9" />
{hi_line}{gears}
		<GameData
			Price="{g.get('price', 1000)}"
			UnlockByExploration="false"
			AddonUnlockByObjective="{lock}"
			UnlockByRank="1"
		>
			<GearboxParams {params} />
			<UiDesc
				UiDesc={quoteattr(g['ui_desc'])}
				UiIcon30x30=""
				UiIcon40x40=""
				UiName={quoteattr(g['ui_name'])}
			/>
		</GameData>
		<GearboxPenaltiesSettings _template="{'Common_offroad' if off else 'Common'}"/>
	</Gearbox>
</GearboxVariants>
"""
    return stem, xml


def _camel(name: str) -> str:
    return "".join(p[:1].upper() + p[1:] for p in name.split("_"))


def lockers(r, L: dict, lock: str) -> tuple[str, dict[str, bytes]]:
    sock = f"{_camel(r.name)}DiffLock"
    block = (f'\t\t<AddonSockets>\n\t\t\t<Socket Names="{sock}" Offset="(0; 0; 0)" '
             f'ParentFrame="ChassisBone_cdt" />\n\t\t</AddonSockets>\n')
    xml = f"""<_templates Include="trucks" />
<TruckAddon>
	<TruckData DiffLockInstalled="true" />
	<PhysicsModel _template="Invisible" />
	<GameData
		CameraPreset="default"
		Category="diff_lock"
		Price="{L.get('price', 1000)}"
		UnlockByExploration="false"
		AddonUnlockByObjective="{lock}"
		UnlockByRank="1"
	>
		<UiDesc
			UiDesc={quoteattr(L['ui_desc'])}
			UiIcon30x30=""
			UiIcon40x40=""
			UiName={quoteattr(L['ui_name'])}
		/>
		<InstallSocket Type="{sock}" />
	</GameData>
</TruckAddon>
"""
    return block, {f"classes/trucks/{r.name}_tuning/{r.name}_lockers.xml": xml.encode("utf-8")}


def _socket(xml: str, tag: str, default: str, ours: list[str], only_own: bool = False) -> str:
    m = re.search(rf'<{tag} Default="[^"]*" Type="([^"]*)" />', xml)
    if not m:
        raise SystemExit(f"powertrain: no {tag} in the truck XML")
    # "only_own": the template's stock parts are not offered (owner 11-25: no diesels on the Cybertruck)
    kept = [] if only_own else [t.strip() for t in m.group(1).split(",") if t.strip() and t.strip() not in ours]
    new = f'<{tag} Default="{default}" Type="{", ".join(ours + kept)}" />'
    return xml[:m.start()] + new + xml[m.end():]


def apply(r, xml: str) -> tuple[str, str, dict[str, bytes]]:
    """(truck xml, sockets block, class files): our parts listed first and fitted as standard."""
    P = r.powertrain
    lock = _lock(P)
    files: dict[str, bytes] = {}
    if P.get("engines"):
        stems = []
        for e in P["engines"]:
            stem, body = engine_file(r, e, lock)
            files[f"classes/engines/{stem}.xml"] = body.encode("utf-8")
            stems.append(stem)
        xml = _socket(xml, "EngineSocket", f"{r.name}_{P['engines'][0]['name']}", stems, P.get("only_own", False))
    if P.get("gearboxes"):
        stems = []
        for g in P["gearboxes"]:
            stem, body = gearbox_file(r, g, lock)
            files[f"classes/gearboxes/{stem}.xml"] = body.encode("utf-8")
            stems.append(stem)
        xml = _socket(xml, "GearboxSocket", f"{r.name}_{P['gearboxes'][0]['name']}", stems, P.get("only_own", False))
    block = ""
    if P.get("lockers"):
        xml, n = re.subn(r'DiffLockType="\w+"', 'DiffLockType="Uninstalled"', xml)
        if n < 1:
            raise SystemExit("powertrain: no DiffLockType in the truck XML")
        block, lf = lockers(r, P["lockers"], lock)
        files.update(lf)
    return xml, block, files
