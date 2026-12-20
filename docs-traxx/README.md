# Doc's TRAXX for Expeditions

Triangular rubber track units in place of the wheels for **Expeditions: A MudRunner Game** on PC. The steering stays,
like a real track conversion. The first unit is the **Doc's TRAXX 65 Series**: 44 in long, 30 in tall and 15 in wide
(1.12 × 0.76 × 0.38 m), 289 lb (131 kg) a corner, sized for a half-ton truck.

It has three parts:

| Part | What it is | Where it comes from |
|---|---|---|
| **The mod** | One wheel set, `docs_traxx_65`, with one tire (belt, frame and inner wheels in one model) and one hidden rim, so a track never comes apart from its frame | mod.io (subscribe in game or on the site) |
| **The track plugin** | `hid.dll` + `TrackPlugin.ini` + `TrackPlugin_mt65.txt`, next to `Expeditions.exe` | this tool installs it |
| **`docs_traxx.py`** | Offers the set on the stock scout-class trucks, on a scout-class truck from a mod you have, or on your own truck before you publish it | this folder, or the release exe |

Without the plugin, a track unit rolls over like a wheel. **PC only.**

> **Status (2026-12-18):** verified in game on the Scout 800: no spin, the mud footprint, tilt with the ground over
> rocks, and the belt moving around the frame. Waiting for an in-game check: the inner wheels turning and the
> passenger-side belt. The stock-truck patch was tested on a copy of `initial.pak` (the 18 scout-class trucks; add, add
> again and remove give every file back). Adding to a mod truck was tested on a copy of a third-party truck mod. Only the Scout
> has been driven on tracks in game.
>
> **Not released yet:** the mod has no file on mod.io, and the exe comes with the release. Don't run the tool on your
> game before then: a truck that names a wheel set the game can't find hides its other added wheel sets.

## Install

1. Subscribe to **Doc's TRAXX** on mod.io and start the game once, so it downloads. Then close the game.
2. Run `DocsTraxx-for-Expeditions.exe` and choose **1**: it installs the plugin and offers Doc's TRAXX on every stock
   scout-class truck. It lists the changes first and asks before writing.
3. In the garage, open **Tires**, pick **Doc's TRAXX 65 Series**, and buy it for every wheel.

From Python 3.10+:

```
python docs_traxx.py --plugin
python docs_traxx.py --vanilla --plan
python docs_traxx.py --vanilla
```

**Before you unsubscribe from the mod**, run `--vanilla --remove`. A truck that names a wheel set the game can't find
also hides the other wheel sets added to it.

A game update or file repair puts `initial.pak` back: run `--vanilla` again.

## Sizes

The 65 Series is a scout-class unit. Only trucks whose own file says `TruckType="SCOUT"` get it: the 18
stock scouts, and scout-class trucks from mods. The tool refuses bigger classes (OFFROAD, HEAVY), because a 65
scaled up to their wheels doesn't look right; they wait for units of their own.

Each scout gets the unit at its own default wheel size × 1.118. That's the proportion that fits the Scout 800:
its 0.45 Scale stock wheel becomes a 19.8 in (0.503 m) track radius. The unit's width grows with it. Its inner face
stays where the stock tire's inner face was, so it never moves into the fenders or the frame. `--plan` lists the size
it gives every scout, from 16.3 in (0.414 m) on the DON 71 to 27.7 in (0.704 m) on the Collie PUG 293.

## Truck mods you have

```
python docs_traxx.py --mod-dir "<Documents>\My Games\Expeditions\base\Mods\.modio\mods\<id>" --truck <truck> --plan
python docs_traxx.py --mod-dir "<...>\<id>" --truck <truck>
python docs_traxx.py --mod-dir "<...>\<id>" --truck <truck> --remove
```

This edits the mod's own pak on your PC only and keeps a copy beside it (`<pak>.before_docstraxx`). When mod.io
updates that mod, run it again.

## For truck modders: ship Doc's TRAXX with your truck

Add one line to your truck's source XML before you pack it:

```
python docs_traxx.py --xml "<your project>\Media\classes\trucks\<truck>.xml" --mod-id 6601686
```

It adds a marked line after your last `CompatibleWheels` line, sized from your truck's default wheels:

```xml
<!-- Doc's TRAXX 65 Series (docs_traxx.py) -->
<CompatibleWheels OffsetZ="0.227" Scale="0.503" Type="docs_traxx_65_6601686" />
```

Then, on your truck's mod.io page, list **Doc's TRAXX** as a dependency, so subscribers get the set. Tell players they
need the plugin (this tool) for the track to work. `--remove` takes the line out again. To fit the unit by hand
instead, change `Scale` (the track radius in meters) and `OffsetZ` (meters outward).

## How it works

- **One part:** the set has one tire and one rim. The tire's model holds the belt (55 links), the frame, the sprocket,
  both end idlers and both bogie wheels. The rim is a speck hidden in the hub, so no other rim can be chosen.
- **The plugin** finds track units by a marker in their tire (`SoftForceScale="0.117"`, which no stock tire uses). It:
  - keeps the unit from rolling with the wheel's spin;
  - spreads its weight over a long footprint in mud;
  - tilts it to the slope of the ground it just crossed, so the nose lifts over rocks;
  - moves the belt around the frame as the wheel turns, and turns the inner wheels with it.
- **`TrackPlugin_mt65.txt`** holds where each link and wheel sits in the unit, made by the model build.

## TrackPlugin.ini

| Key | Default | Meaning |
|---|---|---|
| `TrackMarker` | 0.117 | the tire `SoftForceScale` that marks a track unit |
| `FlotationOn` / `Flotation` | 1 / 4 | mud footprint on, and how much it spreads the weight |
| `SinkOffset` / `Drag` | 0.25 / 1 | how deep a unit settles in mud, and how much the mud holds it back |
| `PitchOn` / `HalfLength` / `PitchMax` / `PitchTau` | 1 / 0.56 / 25 / 0.10 | tilt on, half the unit's length in meters, the most it tilts in degrees, and how fast it settles in seconds |

Keys, only while the game window is in front: **Ctrl+F4** mud footprint on/off, **Ctrl+F5/F6** footprint
stronger/weaker, **Ctrl+F8** tilt on/off, **Ctrl+F9** belt and wheel movement on/off. They use Ctrl so they don't clash
with the Skid Steer plugin's F8 and F9 keys. The two plugins can be installed together: they are different files
(`hid.dll` and `version.dll`).

## Files

| File | Job |
|---|---|
| `docs_traxx.py` | stock scouts, scout-class mod trucks, modders' XML, plugin install; menu when run as the exe |
| `test_docs_traxx.py` | add, add again and remove on a COPY of `initial.pak` |
| `build_exe.py` | makes `out/DocsTraxx-for-Expeditions.exe` |
| `plugin/` | the plugin source (`build.bat` needs Visual Studio with the C++ tools) and its two data files |

MIT license. Not affiliated with or endorsed by Saber Interactive.
