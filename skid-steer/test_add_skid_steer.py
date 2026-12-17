"""Tests for add_skid_steer.py on a small made-up truck mod (no game needed):  python test_add_skid_steer.py"""
from __future__ import annotations

import sys
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import add_skid_steer as T  # noqa: E402

TRUCK = """<_templates Include="trucks" />
<Truck Type="truck">
\t<TruckData DiffLockType="Installed">
\t\t<Wheels>
\t\t\t<Wheel Location="front" SteeringAngle="30" Torque="full" Pos="(1; 0.5; 1)" />
\t\t\t<Wheel Location="front" SteeringAngle="30" Torque="full" RightSide="true" Pos="(1; 0.5; 1)" />
\t\t\t<Wheel _template="Rear" Pos="(-1; 0.5; 1)" ConnectedToHandbrake="true" />
\t\t\t<Wheel _template="Rear" RightSide="true" Pos="(-1; 0.5; 1)" ConnectedToHandbrake="true" />
\t\t</Wheels>
\t\t<SuspensionSocket Default="test_truck_suspension_default" Type="s_test_truck" />
\t</TruckData>
</Truck>
"""
SUSP = """<SuspensionSetVariants>
\t<SuspensionSet _template="Normal" Name="test_truck_suspension_default">
\t\t<Suspension Height="0.2" WheelType="front" />
\t\t<GameData Price="1000">
\t\t\t<UiDesc UiDesc="UI_SUSPENSION_DEFAULT_DESC" UiName="UI_SUSPENSION_DEFAULT_NAME" />
\t\t</GameData>
\t</SuspensionSet>
</SuspensionSetVariants>
"""


def make_mod(root: Path) -> Path:
    mod = root / "1234567"
    mod.mkdir()
    with zipfile.ZipFile(mod / "test.pak", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[media]/classes/trucks/test_truck.xml", TRUCK)
        z.writestr("[media]/classes/suspensions/s_test_truck.xml", SUSP)
        z.writestr("[media]/other.txt", "kept as is")
    return mod


def args(mod, **kw):
    return SimpleNamespace(**{"mod_dir": str(mod), "truck": "test_truck", "plan": False, "remove": False, **kw})


def members(pak: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(pak) as z:
        return {n: z.read(n) for n in z.namelist()}


def run_tests() -> int:
    T.game_running = lambda: False
    fails = 0

    def check(name, ok):
        nonlocal fails
        print(("PASS " if ok else "FAIL ") + name)
        fails += not ok

    with tempfile.TemporaryDirectory() as d:
        mod = make_mod(Path(d))
        pak = mod / "test.pak"
        before = members(pak)

        T.run(args(mod, plan=True))
        check("plan changes nothing", members(pak) == before and not (mod / ("test.pak" + T.BAK)).exists())

        T.run(args(mod))
        after = members(pak)
        rep = after.get("[media]/classes/truck_replacements/test_truck_skid.xml", b"").decode()
        wheels = T.wheel_tags(rep)
        check("truck copy: 4 wheels straight and always driven",
              len(wheels) == 4 and all('SteeringAngle="0"' in w.group(0) and 'Torque="default"' in w.group(0) for w in wheels))
        check("truck copy: handbrake kept", rep.count('ConnectedToHandbrake="true"') == 2)
        susp = after["[media]/classes/suspensions/s_test_truck.xml"].decode()
        blk = T.set_block(susp, "test_truck_suspension_default_skid")
        check("set added, swaps in the copy, own name and price",
              blk is not None and 'TruckReplacement="test_truck_skid"' in blk.group(1)
              and f'UiName="{T.UI_NAME}"' in blk.group(1) and f'Price="{T.PRICE}"' in blk.group(1))
        check("default set untouched", T.set_block(susp, "test_truck_suspension_default").group(1)
              == T.set_block(SUSP, "test_truck_suspension_default").group(1))
        check("other members untouched", after["[media]/other.txt"] == before["[media]/other.txt"]
              and after["[media]/classes/trucks/test_truck.xml"] == before["[media]/classes/trucks/test_truck.xml"])
        check("one backup kept", members(mod / ("test.pak" + T.BAK)) == before)

        try:
            T.run(args(mod))
            check("adding twice is refused", False)
        except SystemExit:
            check("adding twice is refused", True)

        T.run(args(mod, remove=True))
        check("remove gives back the original members", members(pak) == before)
    print(f"{'all passed' if not fails else str(fails) + ' failed'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(run_tests())
