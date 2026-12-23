# Skid Steer for Expeditions

Skid (tank) steering for **Expeditions: A MudRunner Game** on PC: the wheels on one side drive against the wheels on
the other, so a truck turns on the spot like a tracked carrier or a skid loader. Two parts:

| Part | What it is |
|---|---|
| **Skid Steer plugin** | `version.dll` + `SherpSkid.ini`, placed next to `Expeditions.exe`. While you drive a truck whose wheels can't steer, steering pushes one side forward and the other back. Let go and the push stops. |
| **`add_skid_steer.py`** | Gives a truck from a mod a **Skid Steer** suspension option in the garage: a copy of the truck with every wheel locked straight and always driven (full-time 4x4). The truck's normal steering stays on its other suspensions. It can also install and remove the plugin. |

Without the plugin, a truck on Skid Steer drives straight and can't turn. Without a Skid Steer suspension, the
plugin does nothing.

> **Status:** verified in game on 2026-12-20 on one truck mod, using the same method this tool applies. The tool's
> add and remove were tested on a copy of a third-party truck mod, file by file. Not yet driven in game on a
> third-party truck.

## Install

**Easiest:** download `SkidSteer-for-Expeditions.exe` from the
[release](https://github.com/Pr1m4lc0d3/expeditions-tools/releases/tag/skid-steer-1.0.0), close the game, and
double-click it. It asks what to do:

1. **install the skid steer plugin**, once;
2. **add Skid Steer to a truck mod**: pick the mod and the truck. It shows what will change and asks before writing.
   Skip this for a truck that already comes with a Skid Steer suspension: it only needs the plugin.

Then start the game, open the truck in the garage, and pick **Skid Steer** under Suspension.

**From Python 3.10+:**

```
python add_skid_steer.py --plugin
python add_skid_steer.py --mod-dir "<Documents>\My Games\Expeditions\base\Mods\.modio\mods\<id>" --truck <truck> --plan
python add_skid_steer.py --mod-dir "<...>\<id>" --truck <truck>
python add_skid_steer.py --mod-dir "<...>\<id>" --truck <truck> --remove
python add_skid_steer.py --plugin --remove
```

To run the plugin part from a Python checkout, build it first (`plugin\build.bat`, see below) or use the release.

## Driving

- Steer to turn. Standing still, the truck pivots on the spot. Moving forward or backward, it turns. In reverse it
  turns the way a car does when you back up.
- Let go and the push stops. After a turn on the spot, the plugin also brakes the wheels for a moment so the truck
  stops where you left it.
- Only the truck you're driving responds. A parked skid steer truck stays put while you drive something else.
- Keys, only while the game window is in front: **F9** on/off, **F10** stronger, **F11** weaker, **F8** flips the
  direction for the session. To keep a direction, set `Flip` in `SherpSkid.ini`.
- Steering input comes from the keyboard (A/D and arrow keys) and an Xbox-style gamepad's left stick. A racing wheel
  or rebound keys are not seen.

## SherpSkid.ini

| Key | Default | Meaning |
|---|---|---|
| `StartOn` | 1 | 1 = on when the game starts (F9 toggles) |
| `AnyTruck` | 0 | 0 = only trucks whose wheels can't steer; 1 = every truck (testing only) |
| `K` | 0.225 | push strength, as a share of the reference torque (F10/F11 change it in game) |
| `TorqueRef` | 125000 | the reference torque. It's fixed, so changing gear doesn't change the push |
| `StandPush`, `FastPush` | 1.0, 1.0 | strength standing still, and at `FullSpeed` and above |
| `FullSpeed` | 10 | wheel spin (rad/s) that counts as full speed for the two settings above and for `WMax` |
| `StandLimit` | 2.5 | speed limit for a turn on the spot: a wheel this many rad/s ahead gets no more push |
| `WMax` | 5 | the same limit at `FullSpeed` |
| `Hold` | 0.2 | keeps a turn on the spot in place and stops it when you let go; 0 = off, higher = firmer |
| `Yaw` | 0 | turns the truck body itself at speed; 0 = off |
| `Cap` | 0.3 | hard cap per wheel, as a share of the reference torque |
| `DeadZone` | 0.15 | steering below this (0 to 1) does nothing |
| `Flip` | -1 | steering direction, 1 or -1 |
| `Trace` | 0 | 1 = write per-wheel diagnosis files (`SherpSkidTrace.csv`, `SherpSkidCtl.csv`) next to the ini |

The plugin writes `SherpSkid.log` in the same folder.

## What changes in a truck mod

- **New:** `classes/truck_replacements/<truck>_skid.xml`, a copy of the truck with every `<Wheel>` set to
  `SteeringAngle="0"` and `Torque="default"`.
  - Measured in game: `"default"` wheels are driven in 2WD and in AWD; `"full"` wheels are driven only with AWD
    engaged. A truck whose wheels are all `"full"` doesn't move in 2WD.
  - The handbrake stays as the author set it. Without it, the idle truck rolls.
- **Changed:** the truck's suspension file gets one more set, `<default set>_skid`, named "Skid Steer". It's a copy
  of the default set with `TruckReplacement` pointing at that copy. `TruckReplacement` is the game's own way of
  swapping in a different truck for one suspension; the stock Kelpie uses it.
- One backup of the changed pak: `*.skid_bak`.
- No lockers. A locker forces the left and right wheels to turn together, which is the opposite of skid steering.

**Refused** (the tool says why):
- a truck with no suspension slot;
- a truck whose suspension file comes from the game or another mod. The tool only changes the mod's own files, so
  trucks that came with the game are out too.

## How the plugin works

`Expeditions.exe` loads `version.dll` from its own folder before the one in System32.
- The plugin forwards all 17 of Windows' version functions to the real System32 DLL.
- Then it patches one spot in the game's drivetrain step (RVA `0xCF5CF9`, 13 bytes). The game's own bytes are checked
  first; on any other build the plugin leaves the game alone and says so in the log.
- For each wheel of a truck whose wheels never steer, it adds `side x steer x K x reference torque / driven wheels`
  to that wheel's drive torque. One side gets a forward push and the other a backward one, so the total adds no
  forward push.
- Steering is read from your input, not from the wheels' steering position: the game leaves that position wherever
  it was when the truck stops.

Why a fixed push and not a speed controller: four versions that measured each wheel's speed and corrected it many
times a second either overshot, which looked like the wheels jittering and wiggling after a turn, or were too weak
to pivot. A fixed push can't overshoot. The hold on a turn on the spot only slows wheels down, so it can't either.

`version.dll`, not `dinput8.dll`: the Epic overlay hooks `DirectInput8Create`, and a dinput8 proxy crashed the game on
load with endless recursion.

## Build the plugin

Needs Visual Studio with the C++ tools (any edition). Run `plugin\build.bat`; it finds Visual Studio itself and
writes `plugin\build\version.dll`. `python test_add_skid_steer.py` tests the truck part on a small made-up mod.
`python build_exe.py` builds the Windows program (needs PyInstaller and the built plugin).

## Sharing

Changing a truck on your own PC is yours to do. Uploading someone else's truck with Skid Steer added needs their
permission or their license. A mod.io update of that truck replaces its paks: run the tool again afterwards.

PC only. Consoles can't load a plugin.

MIT license (see the repository's LICENSE).
